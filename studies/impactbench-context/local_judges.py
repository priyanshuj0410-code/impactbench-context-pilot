"""Runs the local judges (qwen3:8b, gemma4:e4b) to the end, in turns, without squeezing the Mac.

Each turn is one heavyq job of about an hour with one model in memory, on a server of its own that ends with the turn,
so other chats' heavy jobs get their place and the MacBook Air rests between turns. The two judges work down the same list
(judge.py shared_order), so a stop at the end of a block leaves a set judged by both, balanced as that function describes.
The judge with fewer records goes first, so holds and restarts don't leave one far behind. Finished work is skipped, so this
can be stopped and started again at any time. It waits for mains power. A judge is given up after three failed turns of its
own, and the run stops after three failed turns in a row across judges. A stop for compressed memory or heat after replies
were saved is not a failed turn: it says more about the other apps than the judge. A change in Ollama, the model or the
judging code stops the run too (judge.py pin_server). It makes no Claude API calls.

To start it, and again after a restart or logout, which end it (nothing resumes it by itself):
    ../../external/impactbench/.venv/bin/python local_judges.py --runs main --detach

To stop it, with its turn (the second part is for a job left by a driver that was killed outright):
    kill $(cat data/judgements/local-driver.pid); pkill -f "judge.py local"

--work targets runs step 3 of the extension (PHD-290) the same way: local_targets.py's turns, the local models as targets
with Haiku as the simulated user through the API, its logs and pid file in data/targets-state. --runs is required and must
not be a run of the Claude targets. The queue limits are the owner's for these runs (13 Nov 2026):
    HEAVYQ_MAX_SQUEEZED_GB=15 HEAVYQ_BIG_DISK_GB=15 PYTHONDONTWRITEBYTECODE=1 \
        ../../external/impactbench/.venv/bin/python local_judges.py --work targets --runs local-targets --detach
    kill $(cat data/targets-state/local-driver.pid); pkill -f local_targets.py      # to stop it
--work ident runs step 6 (PHD-290) the same way: local_ident.py's turns, the local models answering the identification
prompt for every conversation of the runs given (default main,local-targets), its logs and pid file in data/ident-state:
    HEAVYQ_MAX_SQUEEZED_GB=15 HEAVYQ_BIG_DISK_GB=15 PYTHONDONTWRITEBYTECODE=1 \
        ../../external/impactbench/.venv/bin/python local_judges.py --work ident --detach
    kill $(cat data/ident-state/local-driver.pid); pkill -f local_ident.py      # to stop it
The drivers may be alive at once, so stop one by its pid file, never with pkill -f local_judges.py.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from memwatch import brief, on_battery, readings

HERE = Path(__file__).parent
HEAVYQ = os.path.expanduser("~/.claude/heavy-queue/heavyq")
# id, free memory the model needs before it loads (%), checked by the job once it has its turn. The queue itself is asked
# for only QUEUE_MIN_FREE: a ticket waiting there for more would hold back other chats' jobs, with no time limit.
JUDGES = [("qwen3-8b", 50), ("gemma4-e4b", 50)]  # Gemma's was 65 until the owner lowered it on 10 Nov 2026, to run with Dia open
QUEUE_MIN_FREE = 50
TURN_MINUTES = 60
HOLD_MINUTES = 60  # a held job gives up after this long, so the log shows the wait and the readings behind it
REST_S, AFTER_FAILURE_S, POWER_POLL_S = 300, 900, 300
MAX_FAILURES = 3
ALL_DONE, WORK_LEFT, BATTERY, HELD, REFUSED, GIVEN_UP, SERVER_CHANGED, MEMORY_STOP = 0, 10, 5, 75, 4, 7, 8, 3
RUN_LOG, TURNS = HERE / "data/judgements/local-run.log", HERE / "data/judgements/local-turns.log"
WORK = "judge"  # or "targets" or "ident", set by --work
TARGETS_STATE = HERE / "data/targets-state"
IDENT_STATE = HERE / "data/ident-state"
IDENT_RUNS = "main,local-targets"
WHAT = {"judge": "judges", "targets": "targets", "ident": "identifiers"}
BUDGET_STOP = 9  # local_targets.py: the simulated user's budget is spent
FROZEN_SERVER = str(HERE.parent.parent / "external/ollama-0.40.7/Ollama.app/Contents/Resources/")
# A stop with replies saved, for causes that say nothing against the judge. A minute of warning pressure joined them on
# 11 Nov 2026, the owner's choice, as Dia brings it on. Critical pressure, swap, free memory and the rest count.
NOT_A_FAILURE = re.compile(r"stopped: (compressed memory grew|the Mac at heat level|memory pressure at warning for) .*?; saved [1-9]\d* (replies|conversations)")
WAIT_NOTE_S = 2 * 3600  # a turn waiting at the queue's start gate has no time limit, so the log must say so
NOTICE_EVERY_S = 10 * 3600  # for each cause of a hold
# heavyq's own advice lists apps by resident memory, and an app's compressed share is often much smaller
ADVICE = {"compressed": "Restarting the Mac clears it most surely; then start the run again as the README says.",
          "the disk has": "Free some disk space and it goes on by itself."}
# While Dia is open only Gemma runs, and Qwen waits for Dia to close even when Gemma is finished or given up: on 10 Nov
# Qwen's tries stopped within seconds with Dia open and Gemma's turn ran (the owner's choice). With Dia closed the judge
# with fewer records goes first, as before.
BROWSER, WHILE_BROWSER = "/Dia.app/", "gemma4-e4b"
# 19 Nov 2026, the owner's choice ("try running qwen with dia running"): while this file exists Qwen may run with Dia open
# too, in every mode. The memory stops still apply. Delete the file to go back to Gemma only.
BOTH_WITH_BROWSER = HERE / "data/both-with-dia"
current: subprocess.Popen | None = None  # the turn under way
told: dict = {}  # cause: when the owner was last told


def log(line: str) -> None:
    stamped = f"{datetime.now():%Y-%m-%d %H:%M} {line}"
    with RUN_LOG.open("a") as f:
        f.write(stamped + "\n")
    try:
        print(stamped, flush=True)
    except OSError:
        pass


def tell(line: str) -> bool:
    """A notice on the owner's screen: nobody reads the logs for days. One that can't be shown is logged."""
    try:
        done = subprocess.run(["osascript", "-e", f'display notification {json.dumps(line, ensure_ascii=False)} with title "ImpactBench local {WHAT[WORK]}"'],
                              capture_output=True, timeout=20)
        if done.returncode == 0:
            return True
        why = done.stderr.decode(errors="replace").strip()[:200]
    except (OSError, subprocess.SubprocessError) as e:
        why = str(e)
    log(f"could not show a notice: {why}")
    return False


def tell_once(cause: str, line: str) -> None:
    """At most one notice for each cause every NOTICE_EVERY_S. One that couldn't be shown is tried again next time."""
    if time.time() - told.get(cause, 0) >= NOTICE_EVERY_S and tell(line):
        told[cause] = time.time()


def end_run(line: str, code: int) -> None:
    log(line)
    tell(line)
    sys.exit(code)


def size(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def written_since(path: Path, mark: int) -> str:
    with path.open("rb") as f:
        f.seek(mark)
        return f.read().decode("utf-8", "replace")


def sweep() -> None:
    """A job killed outright can't end its server, which has its own session. Orphans of the frozen copy only: never the
    everyday app, and never the server of a job still alive."""
    try:
        rows = subprocess.run(["ps", "-axo", "pid=,ppid=,pgid=,command="], capture_output=True, text=True, errors="replace",
                              timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return
    for row in rows.splitlines():
        f = row.split(None, 3)
        if len(f) == 4 and f[1] == "1" and FROZEN_SERVER in f[3] and int(f[2]) > 1:
            log(f"ending a server left behind by a job that died: {f[3][:80]}")
            try:
                os.killpg(int(f[2]), signal.SIGKILL)
            except OSError:
                pass


def records(runs: str, judge_id: str) -> int:
    if WORK == "ident":
        return sum(1 for r in runs.split(",") for _ in (HERE / "data/identification" / r / judge_id).glob("*/s??_c??.json"))
    if WORK == "targets":
        return sum(1 for _ in (HERE / "data/runs" / runs / judge_id).glob("s*.json"))
    return sum(1 for _ in (HERE / "data/judgements" / runs / judge_id).glob("*/s*.json"))


def browser_open() -> bool:
    try:
        return BROWSER in subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return True  # can't tell: the smaller judge is the safer guess


def order(runs: str, pending: list) -> list:
    """The judge with fewer records first, or only Gemma while Dia is open (unless BOTH_WITH_BROWSER), which may leave none to run."""
    ranked = sorted(pending, key=lambda j: records(runs, j[0]))
    if BOTH_WITH_BROWSER.exists() or not browser_open():
        return ranked
    return [j for j in ranked if j[0] == WHILE_BROWSER]


def turn(runs: str, judge_id: str, min_free: int, env: dict) -> int:
    global current
    mark = size(TURNS)
    with TURNS.open("a") as out:
        out.write(f"--- {datetime.now():%Y-%m-%d %H:%M} {judge_id} queued\n")
        out.flush()
        current = subprocess.Popen(
            [HEAVYQ, "run", "--big-model", "--min-free", str(QUEUE_MIN_FREE), "--max-hold", str(HOLD_MINUTES),
             "--label", f"ImpactBench local {WHAT[WORK][:-1]} {judge_id}", "--", sys.executable,
             *(["local_targets.py", "--runs", runs, "--target", judge_id] if WORK == "targets"
               else ["local_ident.py", "--runs", runs, "--identifier", judge_id] if WORK == "ident"
               else ["judge.py", "local", "--runs", runs, "--judges", judge_id]), "--minutes", str(TURN_MINUTES),
             "--min-free", str(min_free)],
            cwd=HERE, env=env, stdout=out, stderr=out)
        started = time.time()
        while True:
            try:
                return current.wait(timeout=WAIT_NOTE_S)
            except subprocess.TimeoutExpired:  # the queue's start gate and the lock have no time limit
                said = [l.removeprefix("heavyq: ") for l in written_since(TURNS, mark).splitlines() if l.startswith("heavyq: ")]
                now, hours = said[-1] if said else "heavyq status says why", f"{(time.time() - started) / 3600:.0f} h"
                log(f"{judge_id}: this turn has been queued or running for {hours}: {now}")
                if not now.startswith("running"):
                    tell_once("wait", f"No judging for {hours}: {now}")


def detach(runs: str) -> None:
    state = {"targets": TARGETS_STATE, "ident": IDENT_STATE}.get(WORK, HERE / "data/judgements")
    state.mkdir(parents=True, exist_ok=True)
    pid_file = state / "local-driver.pid"
    old = pid_file.read_text().strip() if pid_file.exists() else ""
    if old and "local_judges.py" in subprocess.run(["ps", "-p", old, "-o", "command="], capture_output=True, text=True).stdout:
        sys.exit(f"already running, pid {old}")
    with (state / "local-driver.out").open("a") as out:
        p = subprocess.Popen([sys.executable, __file__, "--runs", runs, "--work", WORK], cwd=HERE,
                             stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
    pid_file.write_text(f"{p.pid}\n")
    print(f"started, pid {p.pid}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", help=f"judge: default main; targets: required; ident: default {IDENT_RUNS}")
    ap.add_argument("--detach", action="store_true", help="run in the background, past the end of this terminal or chat")
    ap.add_argument("--work", choices=["judge", "targets", "ident"], default="judge")
    a = ap.parse_args()
    if a.work == "targets" and (not a.runs or a.runs.startswith("main")):
        sys.exit("--work targets needs --runs, and not a run of the Claude targets")
    a.runs = a.runs or (IDENT_RUNS if a.work == "ident" else "main")
    if a.work == "targets":
        WORK, RUN_LOG, TURNS = "targets", TARGETS_STATE / "local-run.log", TARGETS_STATE / "local-turns.log"
        TARGETS_STATE.mkdir(parents=True, exist_ok=True)
    elif a.work == "ident":
        WORK, RUN_LOG, TURNS = "ident", IDENT_STATE / "local-run.log", IDENT_STATE / "local-turns.log"
        IDENT_STATE.mkdir(parents=True, exist_ok=True)
        empty = [r for r in a.runs.split(",") if not any((HERE / "data/runs" / r).glob("*/*.json"))]
        if empty:
            sys.exit(f"no conversations in data/runs/{', '.join(empty)}")
    elif not any((HERE / "data/runs" / a.runs).glob("*/*.json")):
        sys.exit(f"no conversations in data/runs/{a.runs}")
    if a.detach:
        detach(a.runs)
        sys.exit(0)
    env = {**os.environ, "ANTHROPIC_API_KEY": "disabled-no-claude-api", "LITELLM_LOCAL_MODEL_COST_MAP": "True"}
    if WORK == "targets":  # the simulated user is Haiku through the API, which reads the key from external/impactbench/.env
        env.pop("ANTHROPIC_API_KEY")
    subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())])  # no system sleep on mains power while this runs
    log(f"driver started, pid {os.getpid()}")

    def on_crash(kind, value, tb) -> None:
        log(f"driver died: {kind.__name__}: {value}")
        tell("The judging driver has died and nothing resumes it: see local-driver.out")
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = on_crash

    def on_signal(sig, _) -> None:
        log(f"driver stopped by signal {sig}, and its turn with it")
        if current:
            current.terminate()  # heavyq takes a waiting ticket out of the queue, or ends a running job cleanly
        os._exit(128 + sig)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGHUP, on_signal)
    sweep()
    pending, in_a_row, failed, given_up, last_work = list(JUDGES), 0, {j[0]: 0 for j in JUDGES}, [], time.time()
    while pending:
        chosen = order(a.runs, pending)
        if not chosen:
            log(f"Dia is open: {', '.join(j[0] for j in pending)} waits until it closes")
            while not order(a.runs, pending):
                time.sleep(POWER_POLL_S)
            continue
        for judge in chosen:
            if judge not in order(a.runs, pending):  # Dia opened since the choice
                break
            judge_id, min_free = judge
            if on_battery():
                log("on battery: waiting for mains power")
                while on_battery():
                    time.sleep(POWER_POLL_S)
                log("back on mains power")
            turns_mark, run_mark, started = size(TURNS), size(RUN_LOG), time.time()
            try:
                code = turn(a.runs, judge_id, min_free, env)
            except OSError as e:
                log(f"{judge_id}: could not start the turn: {e}")
                code = 1
            sweep()
            log(f"{judge_id}: turn ended with exit {code}; {brief(readings())}")
            whole_hold = code == HELD and time.time() - started >= HOLD_MINUTES * 60  # the queue's gate, which holds both judges alike
            if code in (HELD, REFUSED):
                said = [l for l in written_since(TURNS, turns_mark).splitlines() if l and not l.startswith(("memory:", "heavyq: running", "---"))]
                why = re.sub(r"^gave up after [\d.]+ min held: ", "", said[-1].removeprefix("heavyq: ")).split(", then queue it again")[0] if said else "see local-turns.log"
                log(f"{judge_id}: not now: {why}")
                first, _, rest = why.partition(". ")
                if whole_hold or len(pending) == 1 or time.time() - last_work >= NOTICE_EVERY_S:
                    advice = next((v for k, v in ADVICE.items() if k in first), rest)
                    tell_once(re.sub(r"[\d.]+", "", first), f"Held, no judging: {first}. {advice}".strip())
            if code == BUDGET_STOP:
                end_run("stopping: the simulated user's budget is spent, see local_targets.py --budget", 1)
            if code == SERVER_CHANGED:
                end_run("stopping: Ollama, the model, the judging code or the prompt cache setting changed, see local-turns.log", 1)
            if code == GIVEN_UP:
                log(f"{judge_id}: finished, but some of its requests were given up, see its failed-requests.json")
                given_up.append(judge_id)
            if code in (ALL_DONE, GIVEN_UP):
                pending.remove(judge)
            worked = code in (ALL_DONE, GIVEN_UP, WORK_LEFT) or (code == MEMORY_STOP and NOT_A_FAILURE.search(written_since(RUN_LOG, run_mark)))
            if worked:
                in_a_row, failed[judge_id], last_work = 0, 0, time.time()
            elif code not in (BATTERY, HELD, REFUSED):  # a refusal or a hold means not now, and no model was loaded
                in_a_row += 1
                failed[judge_id] += 1
                if failed[judge_id] >= MAX_FAILURES:  # first: one judge's own failures give up only that judge
                    log(f"giving up on {judge_id} after {failed[judge_id]} failed turns of its own; finished work is saved")
                    tell(f"Giving up on {judge_id} after {failed[judge_id]} failed turns")
                    pending.remove(judge)
                    given_up.append(judge_id)
                    in_a_row = 0
                elif in_a_row >= MAX_FAILURES:
                    end_run(f"stopping after {in_a_row} failed turns in a row; finished work is saved", 1)
            time.sleep(REST_S if code in (ALL_DONE, GIVEN_UP, WORK_LEFT, HELD, REFUSED) else AFTER_FAILURE_S)
            if worked or whole_hold:
                break  # choose again, so a hold doesn't cost this judge its place and the judge behind catches up
    what = WHAT[WORK]
    after = f"; next, qa.py and trim_leaks.py --runs {a.runs} before any judging" if WORK == "targets" else ""
    end_run((f"finished, but with requests or a whole {what[:-1]} given up: {given_up}" if given_up else f"all local {what} finished")
            + after, 1 if given_up else 0)
