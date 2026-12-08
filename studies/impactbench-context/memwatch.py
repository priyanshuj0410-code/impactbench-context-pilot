"""Stops a local-model job before it can squeeze the Mac (24 GB MacBook Air; heavy-queue playbook, CLAUD-27).

heavyq gates a job's start, but while the job runs it only stops jobs that themselves hold memory. An Ollama model sits
in the server's process, outside the job, so the queue would spare the job and the model would stay. This watches from
inside the job and calls on_stop with the reason. Limits follow equal-lens-trainer's memguard.py. Readings are taken in
place, as heavyq does, since starting a process can fail under the pressure being watched. A reading that can't be taken
stops nothing.
"""
from __future__ import annotations
import ctypes
import os
import struct
import subprocess
import threading
import time

GB = 2 ** 30
SWAP_GROWTH_GB = 1.0
COMPRESSED_GROWTH_GB = 8.0  # 4.0 until 10 Nov 2026, when the owner raised it to try turns with Dia open (PHD-250)
MIN_DISK_GB = 5.0
MIN_FREE_PCT = 10
MAX_SEGMENTS_PCT = 50  # of the kernel's compressor segment limit: 98% in the 22 Oct panic, 6 to 9% on an ordinary day
HOT_LEVEL = 3  # of 0 nominal, 1 moderate, 2 heavy, 3 trapping, 4 sleeping (OSThermalNotification.h); no fan on this Mac, and a test sat at 2
SUSTAINED_S = {"critical": 5, "warning": 60, "low free": 30, "hot": 60}
BATTERY_EVERY_S = 60
_libc = ctypes.CDLL(None)
_heat_token = ctypes.c_int()
_libc.notify_register_check(b"com.apple.system.thermalpressurelevel", ctypes.byref(_heat_token))


def _sysctl(name: str) -> bytes | None:
    buf, n = ctypes.create_string_buffer(64), ctypes.c_size_t(64)
    if _libc.sysctlbyname(name.encode(), buf, ctypes.byref(n), None, ctypes.c_size_t(0)) != 0:
        return None
    return buf.raw[:n.value]


def _number(name: str) -> int | None:
    b = _sysctl(name)
    return int.from_bytes(b, "little") if b and len(b) in (4, 8) else None


def _reading(fn):
    try:
        return fn()
    except Exception:
        return None


def _heat() -> int | None:
    level = ctypes.c_uint64()
    return level.value if _libc.notify_get_state(_heat_token, ctypes.byref(level)) == 0 else None


def readings() -> dict:
    return {
        "pressure": _reading(lambda: _number("kern.memorystatus_vm_pressure_level")),
        "free": _reading(lambda: _number("kern.memorystatus_level")),
        "swap": _reading(lambda: struct.unpack("QQQII", _sysctl("vm.swapusage")[:32])[2] / GB),
        "compressed": _reading(lambda: _number("vm.compressor.pages_compressed") * _number("hw.pagesize") / GB),
        "segments": _reading(lambda: 100 * _number("vm.compressor.segment.total") / _number("vm.compressor.segment.limit")),
        "disk": _reading(lambda: (lambda st: st.f_bavail * st.f_frsize / GB)(os.statvfs("/System/Volumes/Data"))),
        "heat": _reading(_heat),
    }


def brief(r: dict) -> str:
    return " ".join(f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items())


def on_battery() -> bool:
    try:
        return "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return False


def check(now: dict, base: dict, since: dict, t: float) -> str:
    """The reason to stop, or "". `since` remembers when each sustained condition began."""
    def sustained(name: str, active: bool) -> bool:
        if not active:
            since.pop(name, None)
            return False
        return t - since.setdefault(name, t) >= SUSTAINED_S[name]

    if sustained("critical", now["pressure"] == 4):
        return "memory pressure critical"
    if sustained("warning", now["pressure"] in (2, 4)):  # apps purging on the critical notice can make it alternate
        return f"memory pressure at warning for {SUSTAINED_S['warning']} s"
    if sustained("low free", now["free"] is not None and now["free"] < MIN_FREE_PCT):
        return f"free memory {now['free']}%, under {MIN_FREE_PCT}%"
    if sustained("hot", now["heat"] is not None and now["heat"] >= HOT_LEVEL):
        return f"the Mac at heat level {now['heat']} for {SUSTAINED_S['hot']} s"
    if now["swap"] is not None and base["swap"] is not None and now["swap"] - base["swap"] >= SWAP_GROWTH_GB:
        return f"swap grew {now['swap'] - base['swap']:.1f} GB"
    if (now["compressed"] is not None and base["compressed"] is not None
            and now["compressed"] - base["compressed"] >= COMPRESSED_GROWTH_GB):
        return f"compressed memory grew {now['compressed'] - base['compressed']:.1f} GB"
    if now["segments"] is not None and now["segments"] >= MAX_SEGMENTS_PCT:
        return f"compressor segments at {now['segments']:.0f}% of the kernel's limit"
    if now["disk"] is not None and now["disk"] < MIN_DISK_GB:
        return f"the disk has {now['disk']:.1f} GB free"
    return ""


class Watch(threading.Thread):
    """Checks every few seconds. on_stop(reason, battery) must end the job. peak holds the worst readings seen."""

    def __init__(self, on_stop, every: float = 3):
        super().__init__(daemon=True)
        self.on_stop, self.every = on_stop, every
        self.base = readings()
        self.peak = dict(self.base)

    def run(self) -> None:
        threading.Thread(target=self.power, daemon=True).start()
        since: dict = {}
        while True:
            time.sleep(self.every)
            now, t = readings(), time.monotonic()  # a clock that stops while the Mac sleeps: a sleep is not sustained pressure
            for key, worst in (("swap", max), ("compressed", max), ("segments", max), ("heat", max), ("pressure", max), ("free", min), ("disk", min)):
                if now[key] is not None:
                    self.peak[key] = now[key] if self.peak[key] is None else worst(self.peak[key], now[key])
            why = check(now, self.base, since, t)
            if why:
                self.on_stop(why, False)

    def power(self) -> None:
        """Apart from the memory checks: pmset is a process to start, which can be slow under the pressure being watched."""
        while True:
            time.sleep(BATTERY_EVERY_S)
            if on_battery():
                self.on_stop("the Mac is on battery", True)
