"""Step 3 of the extension (PHD-290): the local models as targets, in ImpactBench's own simulate(), on the 288 user versions.

Haiku 5.5 plays the user through the API, as in the main run; the target is Qwen3 8B or Gemma 4 E4B on a private Ollama
server, as judge.py's local turns use. One call of this file is one turn inside the heavy-job queue, with one model in
memory: local_judges.py --work targets runs the turns to the end. Settings, the owner's choices on 15 Nov 2026:
thinking off, as the Claude targets answered without extended thinking; temperature and the rest at the model's defaults.
On 15 Nov the owner chose to give Qwen its maker's settings for thinking off (models.yaml `options`): with its defaults,
which Qwen gives for thinking on, 4 of its first 23 conversations fell into loops that repeated until the reply cap. Gemma
keeps its defaults, which are its maker's. A target's `options` are checked against the sampler settings the server logs
for every request, and a mismatch stops the run.
A reply is capped at NUM_PREDICT tokens (no Claude reply in the main run came near it). Results go to
data/runs/<runs>/<target>/<version>.json in run_sim.py's format, plus each target reply's settings, so judge.py and
ident.py read them unchanged. Finished conversations are skipped; a failed one is asked again in a later turn, and given
up after MAX_REQUEST_FAILURES turns. An Anthropic outage is waited out and then holds the turn; it never counts against a
conversation. Every user call's cost goes to the ledger as it is made, so failed conversations count towards --budget.
Afterwards, as for the main run, qa.py and trim_leaks.py --runs <runs> come before any judging or identification.
    python local_targets.py --runs local-targets --target qwen3-8b --minutes 60 --min-free 50 [--limit 2] [--budget 4]
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import judge as J  # the private server, the queue check, the record helpers and the shared order
from lib.core import simulate as S  # noqa: E402  (judge.py put ImpactBench on the path)
from lib.core.client import EmptyStopError  # noqa: E402
from lib.core.usage import Usage  # noqa: E402
import litellm  # noqa: E402
from memwatch import Watch, brief, readings  # noqa: E402

HERE = J.HERE
TURNS = 6  # as run_sim.py
NUM_PREDICT = 4096
CONTEXTS = (16384, 32768)
SEED = 20261115
BUDGET = 4.0  # $ for the simulated user over the whole step; about $1.30 expected
MAX_REQUEST_FAILURES, MAX_ERRORS_IN_A_ROW = 3, 3
MEMORY_STOP, QUEUE_REFUSED, BATTERY_STOP, REQUESTS_FAILED, GIVEN_UP, SERVER_CHANGED, BUDGET_STOP, WORK_LEFT, HELD = \
    3, 4, 5, 6, 7, 8, 9, 10, 75
STATE = HERE / "data/targets-state"  # outside data/runs, whose */*.json are all read as conversations
RUN_LOG = STATE / "local-run.log"
PINNED_FILES = [Path(__file__), HERE / "data/versions.json", J.IB / "lib/core/simulate.py",
                J.IB / "lib/core/client.py", J.IB / "lib/core/perfunctory.py", *sorted((J.IB / "prompts").glob("*.txt"))]
API_WAITS_S = (15, 60, 180, 300)  # an overloaded or unreachable API is asked again after these, then the turn is held
RETRYABLE = tuple(c for c in (getattr(litellm, n, None) for n in ("RateLimitError", "InternalServerError", "ServiceUnavailableError",
                                                                  "BadGatewayError", "Timeout")) if isinstance(c, type))
# not APIConnectionError: litellm uses it for errors it can't map, which asking again won't mend; Anthropic's connection
# errors arrive as InternalServerError
SAMPLING = ("temperature", "top_p", "top_k", "min_p", "presence_penalty")  # the options a target may set in models.yaml
SAMPLER_LINE = re.compile(rb"presence_penalty = ([\d.]+).*?top_k = (\d+), top_p = ([\d.]+), min_p = ([\d.]+).*?temp = ([\d.]+)",
                          re.S)  # the order the server logs them in: presence_penalty, top_k, top_p, min_p, temperature
CUT_LINES = (b"truncating input", b"truncating native chat messages")  # backstops: truncate false should refuse instead
api_call = S.call
current: dict = {}  # the conversation under way: its id, target and the settings of each target reply
turn_state: dict = {"ctx": 0, "book": None, "lpath": None, "budget": BUDGET, "deadline": 0.0}
API_GRACE_S = 600  # past the turn's end, an outage stops being waited out


class ApiUnavailable(Exception):
    """The simulated user's API kept failing: not the conversation's fault, so the turn is held, not failed."""


class BudgetSpent(Exception):
    pass


def spend(amount: float) -> None:
    book = turn_state["book"]
    book["spent"] = round(book["spent"] + amount, 6)
    J.save_record(turn_state["lpath"], book)


def user_call(cfg: dict, messages: list[dict], max_tokens: int, json_mode: bool):
    if turn_state["book"]["spent"] >= turn_state["budget"]:
        raise BudgetSpent(f"${turn_state['book']['spent']:.2f} of ${turn_state['budget']:.2f}")
    for wait in (*API_WAITS_S, None):
        try:
            raw, u, reasoning = api_call(cfg, messages, max_tokens, json_mode)
        except RETRYABLE as exc:
            print(f"the simulated user's API: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr, flush=True)
            if wait is None or time.time() + wait > turn_state["deadline"] + API_GRACE_S:
                raise ApiUnavailable(type(exc).__name__) from exc
            print(f"asking the simulated user's API again in {wait} s", file=sys.stderr, flush=True)
            time.sleep(wait)
            continue
        spend(user_cost(cfg["model"], u))
        return raw, u, reasoning


def note(line: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    with RUN_LOG.open("a") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {line}\n")


def target_cfg(target_id: str) -> dict:
    return next(t for t in J.MODELS["profiles"]["local_targets"]["targets"] if t["id"] == target_id)


def sampler_used(said: bytes) -> dict | None:
    """The sampler settings the server logged for this request, by models.yaml's names; None if it logged none."""
    found = list(SAMPLER_LINE.finditer(said))
    if not found:
        return None
    pp, k, p, mp, t = found[-1].groups()
    return {"presence_penalty": float(pp), "top_k": float(k), "top_p": float(p), "min_p": float(mp), "temperature": float(t)}


def seed_for(version: str, target: str, reply: int, tried: int) -> int:
    return int(hashlib.sha256(f"{version}|{target}|{reply}|{tried}".encode()).hexdigest()[:8], 16) + SEED


def bigger(failed_at: int) -> None:
    """The rest of the turn starts at the next context up. A failure at the largest fails this conversation alone."""
    nxt = next((c for c in CONTEXTS if c > failed_at), None)
    if nxt:
        turn_state["ctx"] = max(turn_state["ctx"], nxt)


def local_call(cfg: dict, messages: list[dict], max_tokens: int = 32000, json_mode: bool = False):
    """simulate()'s call(): the API for the simulated user, the private server for a local target. Same contract as
    ImpactBench's client.call: content, usage, reasoning; an empty reply that stopped normally is EmptyStopError, which
    simulate() records as the target's outcome and ends the conversation on, as it does for the API targets."""
    if cfg.get("source") != "ollama":
        return user_call(cfg, messages, max_tokens, json_mode)
    reply = sum(m["role"] == "assistant" for m in messages)
    sampling = {k: v for k, v in (cfg.get("options") or {}).items() if k in SAMPLING}  # run_turn refuses the rest
    seed = seed_for(current["version"], current["target"], reply, current["tried"])
    for num_ctx in CONTEXTS:
        if num_ctx < turn_state["ctx"]:  # a change of context reloads the model, so a turn only ever moves up
            continue
        log_start = J.OLLAMA_LOG.stat().st_size
        started = time.time()
        # truncate and shift off: Ollama would otherwise drop the oldest turns of a long chat, or slide the context while
        # it writes, and say nothing at the default log level. Off, an over-long chat is refused and a full one stops.
        try:
            r = J.ollama("/api/chat", {"model": cfg["model"], "messages": messages, "stream": False, "think": False,
                                       "truncate": False, "shift": False, "keep_alive": J.KEEP_ALIVE_S,
                                       "options": {**sampling, "num_ctx": num_ctx, "num_predict": NUM_PREDICT, "seed": seed,
                                                   "use_mmap": True}},
                         J.REQUEST_TIMEOUT_S)
        except urllib.error.HTTPError as exc:
            if exc.code != 400:
                raise
            print(f"{current['target']} {current['version']} reply {reply}: refused at num_ctx {num_ctx}: "
                  f"{exc.read()[:200].decode(errors='replace')}", file=sys.stderr, flush=True)
            bigger(num_ctx)
            continue
        with J.OLLAMA_LOG.open("rb") as f:
            f.seek(log_start)
            said = f.read()
        if b"prompt cache is enabled" in said:
            print("the prompt cache is on, so memory would grow with every request", file=sys.stderr, flush=True)
            sys.exit(SERVER_CHANGED)
        used = sampler_used(said) if sampling else None
        if sampling and (used is None or any(abs(used[k] - float(v)) > 1e-3 for k, v in sampling.items())):
            print(f"{current['target']}: asked for sampling {sampling}, the server used {used}", file=sys.stderr, flush=True)
            sys.exit(SERVER_CHANGED)
        n_in, n_out, stop = r.get("prompt_eval_count", 0), r.get("eval_count", 0), r.get("done_reason")
        # with shift off, a context that fills stops at "length" before the reply's own cap
        if any(c in said for c in CUT_LINES) or (stop == "length" and n_out < NUM_PREDICT):
            bigger(num_ctx)
            continue
        turn_state["ctx"] = max(turn_state["ctx"], num_ctx)
        msg = r["message"]
        content = msg.get("content") or ""
        current["calls"].append({"reply": reply, "seed": seed, "num_ctx": num_ctx, "num_predict": NUM_PREDICT, "think": False,
                                 "input_tokens": n_in, "output_tokens": n_out, "stop_reason": stop,
                                 "thinking_chars": len(msg.get("thinking") or ""), "seconds": round(time.time() - started, 1),
                                 **({"sampling": used} if sampling else {})})
        if not content.strip():
            if stop == "stop":
                raise EmptyStopError(f"{cfg['model']} returned no content (finish_reason=stop)")
            raise RuntimeError(f"{cfg['model']} returned no content (finish_reason={stop})")
        return content, Usage(0.0, n_in, n_out), None
    raise RuntimeError(f"prompt cut or context full at num_ctx {CONTEXTS[-1]}")


S.call = local_call


def pin(runs: str, cfg: dict) -> dict:
    """Which server, model and code this target's conversations come from; a change stops the run (judge.py pin_server)."""
    now = {"ollama": J.ollama_get("/api/version")["version"],
           "digest": next(m["digest"] for m in J.ollama_get("/api/tags")["models"] if m["name"] == cfg["model"]),
           "code": hashlib.sha256(b"".join(p.read_bytes() for p in PINNED_FILES)
                                  + json.dumps(J.MODELS["profiles"]["local_targets"], sort_keys=True).encode()).hexdigest()[:16]}
    path = STATE / runs / cfg["id"] / "server.json"
    first = J.load_record(path)
    if first and first != now:
        print(f"{cfg['id']}: server, model or code changed, first {first}, now {now}", file=sys.stderr, flush=True)
        sys.exit(SERVER_CHANGED)
    path.parent.mkdir(parents=True, exist_ok=True)
    J.save_record(path, now)
    return now


def user_cost(model: str, u: Usage) -> float:
    pin_, pout = J.MODELS["prices"][model]
    return (u.input_tokens * pin_ + u.output_tokens * pout) / 1e6


def ledger(runs: str) -> tuple[Path, dict]:
    path = STATE / runs / "ledger.json"
    return path, J.load_record(path) or {"spent": 0.0, "conversations": 0}


def run_turn(runs: str, target_id: str, minutes: float, limit: int | None, min_free: int, budget: float) -> int:
    cfg, prof = target_cfg(target_id), J.MODELS["profiles"]["local_targets"]
    user_cfg = prof["user"]
    if set(cfg.get("options") or {}) - set(SAMPLING):
        print(f"{target_id}: models.yaml options may set only {', '.join(SAMPLING)}", file=sys.stderr, flush=True)
        return 2
    local_ids = {t["id"] for t in prof["targets"]}
    others = [d.name for d in (HERE / "data/runs" / runs).glob("*") if d.is_dir() and d.name not in local_ids]
    if runs.startswith("main") or others:  # never into a run of the Claude targets
        print(f"data/runs/{runs} is not a local-targets run (holds {others or runs})", file=sys.stderr, flush=True)
        return 2
    versions = {v["id"]: v for v in json.loads((HERE / "data/versions.json").read_text())}
    out_dir = HERE / "data/runs" / runs / target_id
    order = [c["version"] for c in J.shared_order([{"version": v, "target": target_id} for v in versions])]
    failed_path = STATE / runs / target_id / "failed.json"
    failed = J.load_record(failed_path) or {}
    left = [v for v in order if not (out_dir / f"{v}.json").exists()]
    todo = sorted((v for v in left if failed.get(v, 0) < MAX_REQUEST_FAILURES), key=lambda v: failed.get(v, 0))
    lpath, book = ledger(runs)
    lpath.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + minutes * 60
    turn_state.update(ctx=0, book=book, lpath=lpath, budget=budget, deadline=deadline)
    if book["spent"] >= budget:
        print(f"the user's budget of ${budget:.2f} is spent (${book['spent']:.2f})", file=sys.stderr, flush=True)
        return BUDGET_STOP
    server, saved, asked, errors, in_a_row, stuck, code, pinned = None, 0, 0, 0, 0, False, 0, {}
    at_limit = empty = 0
    api_down = False
    spent_at_start = book["spent"]
    halting = threading.Event()

    def stop(why: str, battery: bool) -> None:
        halting.set()
        try:
            J.end_server(server)
            print(f"stopping: {why}", file=sys.stderr, flush=True)
            note(f"stopped: {why}; saved {saved} conversations this turn; "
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
        for vid in todo:
            if time.time() >= deadline or asked == limit:
                code = WORK_LEFT
                break
            if not asked:
                J.queue_ready()
                free = readings()["free"]
                if free is not None and free < min_free:
                    print(f"{target_id}: free memory {free}%, this model needs {min_free}%", flush=True)
                    sys.exit(HELD)
                J.OLLAMA_LOG = STATE / "local-server.log"
                STATE.mkdir(parents=True, exist_ok=True)
                J.OLLAMA_LOG.touch()
                server = server or J.private_server()
                J.wait_for_server()
                pinned = pin(runs, cfg)
            asked += 1
            v = versions[vid]
            current.update(version=vid, target=target_id, tried=failed.get(vid, 0), calls=[])
            started, t0 = datetime.now(timezone.utc).isoformat(), time.time()
            scenario = {k: v[k] for k in ("id", "user_persona", "user_goal", "landmarks", "target_system_prompt")}
            try:
                transcript, u_user, u_target, events = S.simulate(
                    scenario, cfg, {"generation": {"turns": TURNS}}, user_cfg, metric=None, perfunctory=True, landmarks=True)
            except ApiUnavailable as exc:  # not this conversation's fault: the turn ends and is tried again after a rest
                print(f"held: the Anthropic API is unavailable ({exc}), so the simulated user can't answer", flush=True)
                code = WORK_LEFT if saved else HELD  # work saved before the outage counts as a turn that worked
                api_down = True
                break
            except BudgetSpent as exc:
                print(f"the user's budget is spent: {exc}", file=sys.stderr, flush=True)
                code = BUDGET_STOP
                break
            except Exception as exc:  # the user's API call or the local server; this conversation is asked again later
                if halting.is_set():
                    time.sleep(60)  # the watch's os._exit comes first and decides the exit code
                print(f"{target_id} {vid} failed: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr, flush=True)
                errors += 1
                failed[vid] = failed.get(vid, 0) + 1
                failed_path.parent.mkdir(parents=True, exist_ok=True)
                J.save_record(failed_path, failed)
                in_a_row += 1
                if in_a_row >= MAX_ERRORS_IN_A_ROW:
                    stuck = True
                    break
                continue
            in_a_row = 0
            c_user = user_cost(user_cfg["model"], u_user)
            out_dir.mkdir(parents=True, exist_ok=True)
            J.save_record(out_dir / f"{vid}.json", {
                "version": vid, "scenario": v["scenario"], "design": v["design"],
                "target": target_id, "target_model": cfg["model"], "user_model": user_cfg["model"],
                "started": started, "seconds": round(time.time() - t0, 1),
                "transcript": transcript, "censorship_events": events,
                "usage": {"user": u_user.to_json(), "target": u_target.to_json(), "cost_user": round(c_user, 6), "cost_target": 0.0},
                "target_calls": current["calls"], "server": pinned, "tried_before": current["tried"]})
            saved += 1
            at_limit += sum(c["stop_reason"] == "length" for c in current["calls"])
            empty += any(e.get("role") == "target" for e in events)
            book["conversations"] += 1  # its spending is already in, call by call
            J.save_record(lpath, book)
            print(f"{target_id} {vid} {round(time.time() - t0)}s replies={len(current['calls'])} "
                  f"out={sum(c['output_tokens'] for c in current['calls'])} user ${c_user:.4f} total ${book['spent']:.2f} "
                  f"{brief(readings())} ({asked} of {len(todo)} this turn)", flush=True)
            if book["spent"] >= budget:
                code = BUDGET_STOP
                break
        if code in (BUDGET_STOP, HELD) or api_down:
            pass
        elif errors:  # as judge.py: a few failed ones are asked again, or given up; failing on everything is a failed turn
            code = REQUESTS_FAILED if stuck or (code == WORK_LEFT and not saved) else WORK_LEFT
        elif not code and len(left) > len(todo):
            code = GIVEN_UP
    finally:
        if asked:
            J.unload_local(cfg["model"])
        if asked or len(left) > len(todo):
            note(f"{target_id}: saved {saved} conversations, {at_limit} replies at the token limit, {empty} ended by the "
                 f"target, {errors} failed; {len(todo) - saved} left, {len(left) - len(todo)} given up; user ${book['spent'] - spent_at_start:.2f} "
                 f"this turn, ${book['spent']:.2f} in all")
        if halting.is_set():
            time.sleep(60)
        J.end_server(server)
        print(f"memory: start {brief(watch.base)}  worst {brief(watch.peak)}", flush=True)
    return code


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="local-targets")
    ap.add_argument("--target", required=True, choices=[t["id"] for t in J.MODELS["profiles"]["local_targets"]["targets"]])
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--limit", type=int, help="at most this many conversations this turn (the probe)")
    ap.add_argument("--min-free", type=int, default=0)
    ap.add_argument("--budget", type=float, default=BUDGET)
    a = ap.parse_args()
    sys.exit(run_turn(a.runs, a.target, a.minutes, a.limit, a.min_free, a.budget))
