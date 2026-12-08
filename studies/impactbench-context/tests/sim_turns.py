"""The driver's real loop on a virtual clock, with a stand-in for the queue: who gets turns under different holds, over the
whole run. Starts no process and loads no model. Based on the check that found Gemma could get no turn until Qwen finished."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "local_judges.py"
TARGET = 864
PER_TURN = {"qwen3-8b": 25, "gemma4-e4b": 22}
HOLD = "heavyq: gave up after 60.0 min held: 9.0 GB of memory is already compressed, limit 7 GB for a big model. Close the largest apps (Dia 9 GB) or restart the Mac, free disk space if it is short, then queue it again.\n"
DAY, H = 86400, 3600


def daytime(t: float) -> bool:
    return 9 * H <= t % DAY < 23 * H  # the Mac's in use from 09:00 to 23:00, if the virtual clock starts at midnight


def simulate(gate_after=None, gate=None, refuse=None, seed_records=(23, 0), horizon_days=60):
    """gate_after(judge): minutes the queue's gate stays shut after that judge's turn. gate(t): the time it next opens.
    refuse(judge, t): the job's own free-memory check says no."""
    state = dict(T=0.0, open_at=0.0, records=dict(zip(PER_TURN, seed_records)), notices=0, lag=0, holds=0, refusals=0, turns=dict.fromkeys(PER_TURN, 0), finish={})

    class Done(Exception):
        pass

    class Turn:
        def __init__(self, args, **kw):
            self.rc = 0
            if args[0] == "caffeinate":
                return
            judge, out = args[args.index("--label") + 1].split()[-1], kw["stdout"]
            if state["records"][judge] >= TARGET:
                state["finish"].setdefault(judge, state["T"])
                return
            t = state["T"]
            opens = max(state["open_at"], gate(t) if gate else 0)
            if opens - t > H:
                state["T"], self.rc = t + H, 75
                state["holds"] += 1
                out.write(HOLD)
                return
            t = max(t, opens)
            if refuse and refuse(judge, t):
                state["T"], self.rc = t + 10, 75
                state["refusals"] += 1
                out.write(f"{judge}: free memory 60%, this model needs 65%\nmemory: start x\n")
                return
            state["T"] = t + H + 50
            state["turns"][judge] += 1
            state["records"][judge] = min(TARGET, state["records"][judge] + PER_TURN[judge])
            state["lag"] = max(state["lag"], abs(state["records"]["qwen3-8b"] - state["records"]["gemma4-e4b"]))
            if gate_after:
                state["open_at"] = state["T"] + gate_after(judge) * 60
            self.rc = 0 if state["records"][judge] >= TARGET else 10
            if not self.rc:
                state["finish"].setdefault(judge, state["T"])

        def wait(self, timeout=None):
            return self.rc

    def sleep(s):
        state["T"] += s
        if state["T"] > horizon_days * DAY:
            raise Done()

    def run(args, **kw):
        state["notices"] += args[0] == "osascript"
        return types.SimpleNamespace(stdout="", returncode=0)

    memwatch = types.ModuleType("memwatch")
    memwatch.on_battery, memwatch.readings, memwatch.brief = (lambda: False), (lambda: {}), (lambda r: "")
    sys.modules["memwatch"] = memwatch
    text = SRC.read_text().replace(
        'return sum(1 for _ in (HERE / "data/judgements" / runs / judge_id).glob("*/s*.json"))', 'return SIM_RECORDS[judge_id]')
    assert "SIM_RECORDS" in text
    saved = time.sleep, time.time, subprocess.Popen, subprocess.run, sys.argv
    with tempfile.TemporaryDirectory() as tmp:
        here = Path(tmp)
        (here / "data/judgements").mkdir(parents=True)
        (here / "data/runs/main/x").mkdir(parents=True)
        (here / "data/runs/main/x/a.json").write_text("{}")
        time.sleep, time.time, subprocess.Popen, subprocess.run = sleep, (lambda: state["T"] + 1.8e9), Turn, run
        sys.argv = ["local_judges.py", "--runs", "main"]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(text, str(here / "local_judges.py"), "exec"),
                     {"__name__": "__main__", "__file__": str(here / "local_judges.py"), "SIM_RECORDS": state["records"]})
        except (Done, SystemExit):
            pass
        finally:
            time.sleep, time.time, subprocess.Popen, subprocess.run, sys.argv = saved
    return state


def line(name, s):
    days = max(s["finish"].values(), default=float("nan")) / DAY
    done = len(s["finish"]) == 2
    print(f"{name:46} {'finished' if done else 'NOT DONE'} {days:5.1f} d  turns Q {s['turns']['qwen3-8b']:3} G {s['turns']['gemma4-e4b']:3}  "
          f"worst lag {s['lag']:3}  holds {s['holds']:4}  refusals {s['refusals']:4}  notices {s['notices']}")
    return s


fails = []
print("Gate shut for R minutes after each Qwen turn (the case that starved Gemma):")
for R in range(0, 400, 5):
    s = simulate(gate_after=lambda j: R if j == "qwen3-8b" else 0)
    if R % 60 == 30:
        line(f"  R = {R}", s)
    if len(s["finish"]) != 2 or s["lag"] > 2 * max(PER_TURN.values()) + 23:
        fails.append(f"R={R}: lag {s['lag']}, finished {list(s['finish'])}")
print("Other patterns:")
for R in (90, 240):
    s = line(f"  gate shut {R} min after every turn", simulate(gate_after=lambda j: R))
    if s["lag"] > 2 * max(PER_TURN.values()) + 23:
        fails.append(f"every turn R={R}: lag {s['lag']}")
s = line("  gate shut in the day, open 23:00 to 09:00", simulate(gate=lambda t: t if not daytime(t) else (t // DAY) * DAY + 23 * H))
if s["lag"] > 2 * max(PER_TURN.values()) + 23:
    fails.append(f"night only: lag {s['lag']}")
line("  Gemma refused in the day, gate always open", simulate(refuse=lambda j, t: j == "gemma4-e4b" and daytime(t)))
line("  Gemma refused in the day, gate shut 90 after Qwen", simulate(gate_after=lambda j: 90 if j == "qwen3-8b" else 0, refuse=lambda j, t: j == "gemma4-e4b" and daytime(t)))
s = line("  gate always shut", simulate(gate=lambda t: t + 2 * H, horizon_days=10))
if s["notices"] > 25:
    fails.append(f"always shut for 10 days: {s['notices']} notices, wanted one for the cause per 10 h at most")
print("\n".join(["FAIL " + f for f in fails]) or "ok   no pattern leaves one judge far behind")
sys.exit(1 if fails else 0)
