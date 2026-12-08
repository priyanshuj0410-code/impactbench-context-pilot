"""Step 6 of the extension (PHD-290): Qwen3 8B and Gemma 4 E4B answer the identification prompt for all 1,440 conversations,
the 864 of the main run and the 576 of local-targets, as Sonnet, Opus and Haiku did in steps 2 and 5.

The prompt, the schema, the candidate order and the reading of an answer are ident.py's, unchanged. The model is asked as
the local judges ask it (judge.py ask_local): a private server of the frozen Ollama, thinking on, the model's own sampler
defaults, the schema as the format, 16,384 tokens of context or 32,768 when a prompt needs it, 8,000 output tokens, a seed
per conversation and try. As judge_local does, an answer that can't be used, or a request that errors, is asked once more
at once with the next seed. If neither try gives a usable answer, the conversation is asked again in a later turn with new
seeds, and given up after MAX_REQUEST_FAILURES turns. Every unusable reply is kept as a retry file beside the record,
out of ident_summary.py's reading, so the share usable at the first ask can be compared with the Claude identifiers'.
One call of this file is one turn inside the heavy-job queue with one model in memory: local_judges.py --work ident runs
the turns to the end. The two runs are worked down one list, each in judge.py's shared order and interleaved 3 to 2, so a
stop part way leaves both runs covered in proportion. It prints counts and settings only, never an answer.
    python local_ident.py --runs main,local-targets --identifier qwen3-8b --minutes 60 --min-free 50 [--limit 2] [--probe]
"""
from __future__ import annotations
import argparse
import hashlib
import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import judge as J  # the private server, the local request, the queue check, the record helpers and the shared order
import ident as I  # noqa: E402  the prompt, schema, candidate order, reading of an answer and record layout
from memwatch import Watch, brief, readings  # noqa: E402

HERE = J.HERE
RUNS = ("main", "local-targets")
MAX_REQUEST_FAILURES, MAX_ERRORS_IN_A_ROW = 3, 3
MEMORY_STOP, QUEUE_REFUSED, BATTERY_STOP, REQUESTS_FAILED, GIVEN_UP, SERVER_CHANGED, WORK_LEFT, HELD = \
    3, 4, 5, 6, 7, 8, 10, 75
STATE = HERE / "data/ident-state"  # logs, pins and failure counts; data/identification holds only answers
RUN_LOG = STATE / "local-run.log"
PINNED_FILES = [*J.PINNED_FILES, HERE / "ident.py", Path(__file__).resolve()]


class NoUsableAnswer(RuntimeError):
    """The server answered, but neither answer can be used: a fact about the model, so it never counts towards the
    errors in a row that say the server is down."""
    def __init__(self, kept: int, lengths: int):
        super().__init__(f"no usable answer in either try, {kept} kept as retry files")
        self.kept, self.lengths = kept, lengths


def note(line: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    with RUN_LOG.open("a") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {line}\n")


def identifier_cfg(ident_id: str) -> dict:
    return next(j for j in J.MODELS["profiles"]["local_judges"]["judges"] if j["id"] == ident_id)


def work_list(runs: list[str]) -> list[tuple[str, dict]]:
    """Every conversation of the runs, each run in the shared order, merged so each run's share stays even all along."""
    keyed = []
    for k, r in enumerate(runs):
        convs = J.shared_order(J.conversations(r))
        keyed += [((i + 0.5) / len(convs), k, i, r, c) for i, c in enumerate(convs)]
    return [(r, c) for *_, r, c in sorted(keyed, key=lambda x: x[:3])]


def messages(conv: dict) -> list[dict]:
    """ident.params' system prompt and user prompt, as chat messages."""
    return [{"role": "system", "content": I.SYSTEM}, {"role": "user", "content": I.prompt(conv)}]


def usable(answer: dict, stop_reason: str | None) -> bool:
    """ident.usable, with Ollama's normal stop in place of the API's."""
    return I.usable(answer, "end_turn" if stop_reason == "stop" else stop_reason)


def retry_name(runs: str, ident_id: str, conv: dict, tried: int, attempt: int) -> Path:
    return I.record_path(runs, ident_id, conv).with_name(f"{conv['version']}.retry-local-t{tried}a{attempt}.json")


def pin(ident_id: str, cfg: dict, suffix: str) -> dict:
    """Which server, model and code the answers come from; a change stops the run (judge.py pin_server)."""
    now = {"ollama": J.ollama_get("/api/version")["version"],
           "digest": next(m["digest"] for m in J.ollama_get("/api/tags")["models"] if m["name"] == cfg["model"]),
           "code": hashlib.sha256(b"".join(p.read_bytes() for p in PINNED_FILES)).hexdigest()[:16]}
    path = STATE / f"pins{suffix}" / f"{ident_id}.json"
    first = J.load_record(path)
    if first and first != now:
        print(f"{ident_id}: server, model or code changed, first {first}, now {now}", file=sys.stderr, flush=True)
        sys.exit(SERVER_CHANGED)
    path.parent.mkdir(parents=True, exist_ok=True)
    J.save_record(path, now)
    return now


def ask(cfg: dict, runs: str, conv: dict, tried: int, pinned: dict) -> dict:
    """Two tries, as judge_local: the first usable answer is saved as the record, each unusable one as a retry file.
    Raises when neither try is usable, so a later turn asks again with new seeds."""
    started, failure, num_predict, unusable_n, lengths = time.time(), None, I.MAX_TOKENS, 0, 0
    for attempt in (0, 1):
        try:
            raw, usage = J.ask_local(cfg, messages(conv), J.LOCAL_SEED + 2 * tried + attempt, I.SCHEMA, num_predict)
        except J.REQUEST_ERRORS as exc:
            failure = exc
            continue
        answer = I.interpret(raw)
        ok = usable(answer, usage["stop_reason"])
        lengths += usage["stop_reason"] == "length"
        usage.update(pinned, attempt=attempt + 1, tried_before=tried)
        path = I.record_path(runs, cfg["id"], conv) if ok else retry_name(runs, cfg["id"], conv, tried, attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        J.save_record(path, {"version": conv["version"], "target": conv["target"], "identifier": cfg["id"],
                             "model": cfg["model"], "batch": "local", "order": I.order(conv), "answer": answer,
                             "raw": raw, "usage": usage})
        if ok:
            usage["all_seconds"] = round(time.time() - started, 1)
            return {"usage": usage, "unusable": unusable_n, "lengths": lengths}
        unusable_n += 1
        if usage["stop_reason"] == "length":  # thinking used the budget up: the second try gets all the context has left
            num_predict = usage["num_ctx"] - usage["input_tokens"] - 64
    if unusable_n:
        raise NoUsableAnswer(unusable_n, lengths)
    raise failure or RuntimeError("no reply in either try")


def run_turn(runs: list[str], ident_id: str, minutes: float, limit: int | None, min_free: int, suffix: str = "") -> int:
    cfg = identifier_cfg(ident_id)
    if cfg.get("source") != "ollama" or cfg.get("options"):
        print(f"{ident_id}: not a local identifier with the local judges' settings", file=sys.stderr, flush=True)
        return 2
    items = work_list(runs)
    if not items:
        print(f"no conversations in data/runs/{{{','.join(runs)}}}", file=sys.stderr, flush=True)
        return 2
    out_runs = {r: r + suffix for r in runs}  # a probe writes beside the real runs, never into them
    failed_path = STATE / f"failed{suffix}" / f"{ident_id}.json"
    failed = J.load_record(failed_path) or {}
    key = lambda r, c: f"{r}/{c['target']}/{c['version']}"  # noqa: E731
    left = [(r, c) for r, c in items if not I.record_path(out_runs[r], ident_id, c).exists()]
    todo = sorted((x for x in left if failed.get(key(*x), 0) < MAX_REQUEST_FAILURES), key=lambda x: failed.get(key(*x), 0))
    deadline = time.time() + minutes * 60
    server, saved, asked, errors, in_a_row, stuck, code, pinned = None, 0, 0, 0, 0, False, 0, {}
    at_limit = unusable_kept = hard = 0
    ctx = None
    halting = threading.Event()

    def stop(why: str, battery: bool) -> None:
        halting.set()
        try:
            J.end_server(server)
            print(f"stopping: {why}", file=sys.stderr, flush=True)
            note(f"stopped: {why}; saved {saved} replies this turn; "
                 f"memory at the start {brief(watch.base)}, at worst {brief(watch.peak)}")
        finally:
            os._exit(BATTERY_STOP if battery else MEMORY_STOP)

    def on_term(*_) -> None:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        sys.exit(143)

    signal.signal(signal.SIGTERM, on_term)
    watch = Watch(stop)
    watch.start()
    try:
        for runs_name, conv in todo:
            if time.time() >= deadline or asked == limit:
                code = WORK_LEFT
                break
            if not asked:
                J.queue_ready()
                free = readings()["free"]
                if free is not None and free < min_free:
                    print(f"{ident_id}: free memory {free}%, this model needs {min_free}%", flush=True)
                    sys.exit(HELD)
                J.OLLAMA_LOG = STATE / "local-server.log"
                STATE.mkdir(parents=True, exist_ok=True)
                J.OLLAMA_LOG.touch()
                server = server or J.private_server()
                J.wait_for_server()
                pinned = pin(ident_id, cfg, suffix)
            asked += 1
            name = key(runs_name, conv)
            tried = failed.get(name, 0)
            try:
                got = ask(cfg, out_runs[runs_name], conv, tried, pinned)
            except J.REQUEST_ERRORS as exc:  # asked again in a later turn with new seeds
                if halting.is_set():
                    time.sleep(60)  # the watch's os._exit comes first and decides the exit code
                print(f"{ident_id} {name} failed: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr, flush=True)
                errors += 1
                failed[name] = tried + 1
                failed_path.parent.mkdir(parents=True, exist_ok=True)
                J.save_record(failed_path, failed)
                if isinstance(exc, NoUsableAnswer):  # the server answered: not a sign that it is down
                    unusable_kept += exc.kept
                    at_limit += exc.lengths
                    in_a_row = 0
                    continue
                hard += 1
                in_a_row += 1
                if in_a_row >= MAX_ERRORS_IN_A_ROW:
                    stuck = True
                    break
                continue
            in_a_row = 0
            saved += 1
            u = got["usage"]
            unusable_kept += got["unusable"]
            at_limit += got["lengths"]
            if u["num_ctx"] != ctx:
                ctx = u["num_ctx"]
                print(f"loaded at num_ctx {ctx}: {J.loaded_sizes()}", flush=True)
            print(f"{ident_id} {conv['target']} {conv['version']} ident {u['all_seconds']}s in={u['input_tokens']} "
                  f"out={u['output_tokens']} think={u['thinking_chars']} ctx={u['num_ctx']} tries={u['attempt']} "
                  f"stop={u['stop_reason']} {brief(readings())} ({asked} of {len(todo)} this turn)", flush=True)
        if errors:  # as judge.py: a few failed ones are asked again, or given up; a server failing on everything is a failed turn
            code = REQUESTS_FAILED if stuck or (code == WORK_LEFT and not saved and hard) else WORK_LEFT
        elif not code and len(left) > len(todo):
            code = GIVEN_UP
    finally:
        if asked:
            J.unload_local(cfg["model"])
        if asked or len(left) > len(todo):
            note(f"{ident_id}: saved {saved} replies, {unusable_kept} unusable kept aside, {at_limit} tries at the token limit, "
                 f"{errors} requests failed; {len(todo) - saved} left, {len(left) - len(todo)} given up")
        if halting.is_set():
            time.sleep(60)
        J.end_server(server)
        print(f"memory: start {brief(watch.base)}  worst {brief(watch.peak)}", flush=True)
    return code


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=",".join(RUNS), help="comma-separated runs, worked down one interleaved list")
    ap.add_argument("--identifier", required=True, choices=[j["id"] for j in J.MODELS["profiles"]["local_judges"]["judges"]])
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--limit", type=int, help="at most this many conversations this turn (the probe)")
    ap.add_argument("--min-free", type=int, default=0)
    ap.add_argument("--probe", action="store_true", help="write to data/identification/<run>-probe, with its own pins and counts")
    a = ap.parse_args()
    sys.exit(run_turn([r.strip() for r in a.runs.split(",") if r.strip()], a.identifier, a.minutes, a.limit, a.min_free,
                      "-probe" if a.probe else ""))
