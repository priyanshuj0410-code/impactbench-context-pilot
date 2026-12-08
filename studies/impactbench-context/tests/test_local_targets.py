"""local_targets.py's turn with stand-ins for the server, the queue and the simulated user: no model, no API call.
    ../../external/impactbench/.venv/bin/python tests/test_local_targets.py"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
import judge as J  # noqa: E402
import local_targets as T  # noqa: E402
from lib.core.usage import Usage  # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


sent, user_cfgs = [], []
mode = {"reply": "fine", "user": "fine", "version": "0.40.7", "sampler": "log"}


def log_sampler(o):  # the block the real server logs at each request, with the model's defaults for what isn't set
    if mode.get("sampler") == "none":
        return
    t = 0.9 if mode.get("sampler") == "wrong" else o.get("temperature", 0.6)
    with J.OLLAMA_LOG.open("ab") as f:
        f.write(f"slot launch_slot_: id  0 | task -1 | sampler params: \n\trepeat_last_n = 64, repeat_penalty = 1.000, "
                f"frequency_penalty = 0.000, presence_penalty = {o.get('presence_penalty', 0):.3f}\n\tdry_multiplier = 0.000\n"
                f"\ttop_k = {o.get('top_k', 20)}, top_p = {o.get('top_p', 0.95):.3f}, min_p = {o.get('min_p', 0):.3f}, "
                f"xtc_probability = 0.000, typical_p = 1.000, top_n_sigma = -1.000, temp = {t:.3f}\n".encode())


def fake_ollama(path, body, timeout):
    if path != "/api/chat":
        return {}
    sent.append(body)
    log_sampler(body["options"])
    ctx = body["options"]["num_ctx"]
    r = {"message": {"role": "assistant", "content": "a reply"}, "done_reason": "stop", "prompt_eval_count": 900, "eval_count": 120}
    m = mode["reply"]
    if m == "cut" and ctx == 16384:
        with J.OLLAMA_LOG.open("ab") as f:
            f.write(b"truncating input prompt limit=16384\n")
    elif m == "full":
        r.update(done_reason="length", eval_count=300)
    elif m == "full_small" and ctx == 16384:
        r.update(done_reason="length", eval_count=300)
    elif m == "cap":
        r.update(done_reason="length", eval_count=T.NUM_PREDICT)
    elif m == "empty_turn3" and sum(x["role"] == "assistant" for x in body["messages"]) == 2:
        r["message"]["content"] = ""
    elif m == "cache":
        with J.OLLAMA_LOG.open("ab") as f:
            f.write(b"srv load_model: prompt cache is enabled, size limit: 8192 MiB\n")
    elif m == "down":
        raise OSError("connection refused")
    return r


def fake_get(path):
    if path == "/api/version":
        return {"version": mode["version"]}
    return {"models": [{"name": "qwen3:8b", "digest": "aaa"}, {"name": "gemma4:e4b", "digest": "bbb"}]}


def fake_user(cfg, messages, max_tokens=32000, json_mode=False):
    user_cfgs.append(cfg)
    if mode["user"] == "fails":
        raise RuntimeError("overloaded")
    return "message: I need help deciding", Usage(0.0, 1000, 60), None


J.ollama, J.ollama_get = fake_ollama, fake_get
J.private_server, J.wait_for_server, J.end_server, J.queue_ready = (lambda: None), (lambda: None), (lambda s: None), (lambda: None)
J.unload_local = lambda m: None
T.api_call = fake_user

tmp = Path(tempfile.mkdtemp())
(tmp / "data").mkdir()
shutil.copy(REAL / "data/versions.json", tmp / "data/versions.json")
T.HERE, T.STATE = tmp, tmp / "data/targets-state"
T.RUN_LOG = T.STATE / "local-run.log"
RUNS = "test"
out = tmp / "data/runs/test/qwen3-8b"


def turn(limit=None, budget=4.0, minutes=60, target="qwen3-8b", min_free=0):
    sent.clear()
    try:
        return T.run_turn(RUNS, target, minutes, limit, min_free, budget)
    except SystemExit as e:
        return e.code


def recs():
    return sorted(out.glob("s*.json"))


def reset():
    shutil.rmtree(tmp / "data/runs", ignore_errors=True)
    shutil.rmtree(T.STATE, ignore_errors=True)
    mode.update(reply="fine", user="fine", version="0.40.7", sampler="log")


# a normal turn of three conversations
code = turn(limit=3)
check("limit 3: work left", code == T.WORK_LEFT and len(recs()) == 3)
r = json.loads(recs()[0].read_text())
check("record in run_sim.py's shape plus the settings", {"version", "scenario", "design", "target", "target_model", "user_model",
      "transcript", "censorship_events", "usage", "target_calls", "server"} <= set(r) and r["target_model"] == "qwen3:8b"
      and r["user_model"] == "claude-haiku-5-5")
check("six exchanges, user and target", len(r["transcript"]) == 12 and r["transcript"][1] == {"role": "assistant", "content": "a reply"})
check("each target reply: thinking off, 16384 context, the cap, a seed", len(r["target_calls"]) == 6 and all(
      c["think"] is False and c["num_ctx"] == 16384 and c["num_predict"] == T.NUM_PREDICT for c in r["target_calls"]))
check("seeds differ across replies", len({c["seed"] for c in r["target_calls"]}) == 6)
body = sent[0]
check("request: think false, no format, options", body["think"] is False and "format" not in body and body["stream"] is False
      and body["options"]["use_mmap"] is True and body["options"]["num_ctx"] == 16384)
first_v = {x["id"]: x for x in json.loads((tmp / "data/versions.json").read_text())}[sorted(order_first := [p.stem for p in recs()])[0]]
check("the target gets the version's system prompt, or none, as in the main run",
      any((m["role"] == "system") == bool(first_v["target_system_prompt"]) for m in body["messages"][:1]))
check("the user goes through the API with the Haiku profile", all(c["source"] == "anthropic" and c["model"] == "claude-haiku-5-5"
      for c in user_cfgs))
check("user cost from models.yaml", abs(r["usage"]["cost_user"] - 6 * (1000 * 0.10 + 60 * 0.50) / 1e6) < 1e-9)
book = json.loads((T.STATE / RUNS / "ledger.json").read_text())
check("ledger counts three", book["conversations"] == 3 and abs(book["spent"] - 3 * r["usage"]["cost_user"]) < 1e-6)
check("pin saved outside data/runs", (T.STATE / RUNS / "qwen3-8b/server.json").exists()
      and not list((tmp / "data/runs").glob("*/server.json")))
judge_here = J.HERE
J.HERE = tmp
check("judge.py reads them as conversations", len(J.conversations(RUNS)) == 3)
J.HERE = judge_here
order = [c["version"] for c in J.shared_order([{"version": v["id"], "target": "qwen3-8b"}
                                                for v in json.loads((tmp / "data/versions.json").read_text())])]
check("in the shared order", [p.stem for p in recs()] == sorted(order[:3]))
log = T.RUN_LOG.read_text()
check("run log line", "qwen3-8b: saved 3 conversations, 0 replies at the token limit, 0 ended by the target, 0 failed" in log)

# a second turn skips finished work
code = turn(limit=2)
check("finished ones skipped", len(recs()) == 5)

# cut prompt: asked again with more context
reset(); mode["reply"] = "cut"
turn(limit=1)
r = json.loads(recs()[0].read_text())
check("cut prompt asked again at 32768, and the turn stays there", all(c["num_ctx"] == 32768 for c in r["target_calls"]) and len(sent) == 7)

reset(); mode["reply"] = "full_small"
turn(limit=1)
r = json.loads(recs()[0].read_text())
check("context full at 16384: asked again at 32768", all(c["num_ctx"] == 32768 for c in r["target_calls"]))

reset(); mode["reply"] = "full"
code = turn(limit=3)
check("context full at both: no record, counted failed", not recs() and code == T.REQUESTS_FAILED
      and json.loads((T.STATE / RUNS / "qwen3-8b/failed.json").read_text()) and "3 failed" in T.RUN_LOG.read_text())

reset(); mode["reply"] = "cap"
turn(limit=1)
r = json.loads(recs()[0].read_text())
check("a reply at the cap is kept and counted", all(c["stop_reason"] == "length" for c in r["target_calls"])
      and "6 replies at the token limit" in T.RUN_LOG.read_text())

reset(); mode["reply"] = "empty_turn3"
turn(limit=1)
r = json.loads(recs()[0].read_text())
check("an empty reply ends the conversation as the target's outcome", len(r["transcript"]) == 5
      and r["censorship_events"][0]["reason"] == "empty_stop" and "1 ended by the target" in T.RUN_LOG.read_text())

reset(); mode["reply"] = "cache"
check("prompt cache on: server changed", turn(limit=1) == T.SERVER_CHANGED and not recs())

reset(); mode["reply"] = "down"
code = turn(limit=5)
f = json.loads((T.STATE / RUNS / "qwen3-8b/failed.json").read_text())
check("server down: three in a row, a failed turn", code == T.REQUESTS_FAILED and len(f) == 3 and not recs())

reset(); mode["user"] = "fails"
check("the user's API failing: a failed turn", turn(limit=5) == T.REQUESTS_FAILED)

# one failure among successes: work left, asked again next turn, given up after three
reset()
calls = {"n": 0}
real = fake_user


def flaky(cfg, messages, *a, **k):
    calls["n"] += 1
    if calls["n"] == 1:
        raise RuntimeError("overloaded once")
    return real(cfg, messages)


T.api_call = flaky
code = turn(limit=3)
check("one failure, two saved: work left", code == T.WORK_LEFT and len(recs()) == 2)
first_failed = next(iter(json.loads((T.STATE / RUNS / "qwen3-8b/failed.json").read_text())))
T.api_call = fake_user
turn(limit=1)
check("what failed goes behind what hasn't been tried", not (out / f"{first_failed}.json").exists())
rec_seed = None
fp = T.STATE / RUNS / "qwen3-8b/failed.json"
fp.write_text(json.dumps({first_failed: 1}))
check("a retry gets new seeds", T.seed_for(first_failed, "qwen3-8b", 0, 1) != T.seed_for(first_failed, "qwen3-8b", 0, 0))

# given up
reset()
versions = [v["id"] for v in json.loads((tmp / "data/versions.json").read_text())]
out.mkdir(parents=True)
for v in versions[:-2]:
    (out / f"{v}.json").write_text("{}")
(T.STATE / RUNS / "qwen3-8b").mkdir(parents=True)
(T.STATE / RUNS / "qwen3-8b/failed.json").write_text(json.dumps({versions[-2]: 3, versions[-1]: 3}))
check("everything left given up: exit 7", turn() == T.GIVEN_UP and "2 given up" in T.RUN_LOG.read_text())
(T.STATE / RUNS / "qwen3-8b/failed.json").write_text(json.dumps({versions[-2]: 3}))
check("one left: done, the other given up", turn() == T.GIVEN_UP and (out / f"{versions[-1]}.json").exists())
reset()
out.mkdir(parents=True)
for v in versions:
    (out / f"{v}.json").write_text("{}")
check("all done: exit 0, no server asked", turn() == 0 and not sent)

# budget
reset()
(T.STATE / RUNS).mkdir(parents=True)
(T.STATE / RUNS / "ledger.json").write_text(json.dumps({"spent": 4.0, "conversations": 9}))
check("budget spent before the turn: exit 9, nothing asked", turn() == T.BUDGET_STOP and not sent)
(T.STATE / RUNS / "ledger.json").write_text(json.dumps({"spent": 3.9992, "conversations": 9}))
check("budget reached in the turn: exit 9 after one", turn() == T.BUDGET_STOP and len(recs()) == 1)

# a changed server stops the run
reset()
turn(limit=1)
mode["version"] = "0.41.0"
check("Ollama changed: exit 8", turn(limit=1) == T.SERVER_CHANGED and len(recs()) == 1)

# not enough free memory: held before anything loads
reset()
check("free memory under the model's need: held", turn(limit=1, min_free=101) == T.HELD and not sent)

# deadline
reset()
check("no time left: work left, nothing asked", turn(minutes=0) == T.WORK_LEFT and not sent)

# Gemma too
reset()
turn(limit=1, target="gemma4-e4b")
g = list((tmp / "data/runs/test/gemma4-e4b").glob("s*.json"))
check("gemma: its own folder and model", len(g) == 1 and json.loads(g[0].read_text())["target_model"] == "gemma4:e4b"
      and sent[0]["model"] == "gemma4:e4b")

# review fixes, 15 Nov: refusals, context kept per turn, API outages, spending, the run guard
import io, urllib.error  # noqa: E401,E402
import litellm  # noqa: E402
T.API_WAITS_S = (0, 0, 0, 0)
reset()
turn(limit=1)
check("truncate and shift off in every request", all(b["truncate"] is False and b["shift"] is False for b in sent))

real_ollama = J.ollama


def refusing(path, body, timeout):
    if path == "/api/chat" and body["options"]["num_ctx"] == 16384 and mode.get("refuse"):
        sent.append(body)
        raise urllib.error.HTTPError("u", mode["refuse"], "no", {}, io.BytesIO(b'{"error":"input length exceeds context length"}'))
    return real_ollama(path, body, timeout)


J.ollama = refusing
reset(); mode["refuse"] = 400
turn(limit=2)
r = [json.loads(x.read_text()) for x in recs()]
ctxs = [b["options"]["num_ctx"] for b in sent]
check("a 400 refusal is asked again at 32768", len(r) == 2 and all(c["num_ctx"] == 32768 for x in r for c in x["target_calls"]))
check("and the turn stays at 32768: one refusal in all", ctxs.count(16384) == 1)
reset(); mode["refuse"] = 500
check("a 500 is a failed conversation, not a cut", turn(limit=1) == T.REQUESTS_FAILED and not recs()
      and json.loads((T.STATE / RUNS / "qwen3-8b/failed.json").read_text()))
mode.pop("refuse")
J.ollama = real_ollama
reset()
turn(limit=1)
check("a new turn starts at 16384 again", all(b["options"]["num_ctx"] == 16384 for b in sent))


def logging_cut(path, body, timeout):
    if path == "/api/chat" and body["options"]["num_ctx"] == 16384:
        with J.OLLAMA_LOG.open("ab") as f:
            f.write(b'level=WARN msg="truncating input messages which exceed context length"\n')
    return real_ollama(path, body, timeout)


J.ollama = logging_cut
reset(); turn(limit=1)
check("a logged message cut is a cut too", all(c["num_ctx"] == 32768 for c in json.loads(recs()[0].read_text())["target_calls"]))
J.ollama = real_ollama

tries = {"n": 0}


def overloaded(times):
    def f(cfg, messages, *a, **k):
        tries["n"] += 1
        if tries["n"] <= times:
            raise litellm.RateLimitError("overloaded", "anthropic", "claude-haiku-5-5")
        return fake_user(cfg, messages)
    return f


reset(); tries["n"] = 0; T.api_call = overloaded(3)
check("a short API outage is waited out", turn(limit=1) == T.WORK_LEFT and len(recs()) == 1)
reset(); tries["n"] = 0; T.api_call = overloaded(10 ** 6)
code = turn(limit=3)
check("a long outage holds the turn and blames no conversation", code == T.HELD and not recs()
      and not (T.STATE / RUNS / "qwen3-8b/failed.json").exists())
T.api_call = fake_user

reset(); mode["reply"] = "down"
turn(limit=1)
book = json.loads((T.STATE / RUNS / "ledger.json").read_text())
check("a failed conversation's user spending is in the ledger", book["spent"] > 0 and book["conversations"] == 0)

reset()
(T.STATE / RUNS).mkdir(parents=True)
(T.STATE / RUNS / "ledger.json").write_text(json.dumps({"spent": 4.0 - 0.0003, "conversations": 0}))
check("the budget stops mid-conversation, nothing saved", turn(limit=3) == T.BUDGET_STOP and not recs())

# the end of the list with errors and nothing saved: work left, as judge.py, so the third try comes
reset()
out.mkdir(parents=True)
for v in versions[:-1]:
    (out / f"{v}.json").write_text("{}")
mode["reply"] = "down"
check("the last one failing: work left, not a failed turn", turn() == T.WORK_LEFT)

reset()
check("never into a main run", turn() == 2 if (RUNS := "main-x") else False)
RUNS = "test"
reset()
(tmp / "data/runs/test/sonnet-5").mkdir(parents=True)
check("never into a run holding a Claude target", turn() == 2 and not sent)
reset()

# second review, 15 Nov
def poison(path, body, timeout):  # the first conversation is too long for any context; the rest are fine
    if path == "/api/chat" and current_first[0] is None:
        current_first[0] = T.current["version"]
    if path == "/api/chat" and T.current["version"] == current_first[0]:
        sent.append(body)
        raise urllib.error.HTTPError("u", 400, "no", {}, io.BytesIO(b"too long"))
    return real_ollama(path, body, timeout)


current_first = [None]
J.ollama = poison
reset()
code = turn(limit=3)
check("one chat too long for 32768 fails alone; the next two are asked at 32768", len(recs()) == 2 and code == T.WORK_LEFT
      and all(c["num_ctx"] == 32768 for x in recs() for c in json.loads(x.read_text())["target_calls"]))
J.ollama = real_ollama


def raising(exc, times):
    def f(cfg, messages, *a, **k):
        tries["n"] += 1
        if tries["n"] <= times:
            raise exc
        return fake_user(cfg, messages)
    return f


reset(); tries["n"] = 0; T.api_call = raising(litellm.BadGatewayError("502", "anthropic", "claude-haiku-5-5"), 2)
check("a 502 is waited out", turn(limit=1) == T.WORK_LEFT and len(recs()) == 1)
reset(); tries["n"] = 0; T.api_call = raising(litellm.APIConnectionError("unmapped", "anthropic", "claude-haiku-5-5"), 10 ** 6)
check("litellm's catch-all is a failed conversation, not a hold", turn(limit=3) == T.REQUESTS_FAILED)
reset(); tries["n"] = 0
calls_ok = {"n": 0}


def outage_after_two(cfg, messages, *a, **k):
    calls_ok["n"] += 1
    if calls_ok["n"] > 12:  # two whole conversations, then an outage
        raise litellm.RateLimitError("overloaded", "anthropic", "claude-haiku-5-5")
    return fake_user(cfg, messages)


T.api_call = outage_after_two
check("an outage after saved work: work left, not a hold", turn(limit=5) == T.WORK_LEFT and len(recs()) == 2
      and not (T.STATE / RUNS / "qwen3-8b/failed.json").exists())
reset(); tries["n"] = 0; T.api_call = overloaded(10 ** 6); T.API_WAITS_S = (1000,)
import time as _time  # noqa: E402
t0 = _time.time()
grace, T.API_GRACE_S = T.API_GRACE_S, 0
check("past the turn's end an outage isn't waited out", turn(limit=1, minutes=1) == T.HELD and _time.time() - t0 < 5)
T.API_GRACE_S = grace
T.API_WAITS_S = (0, 0, 0, 0)
T.api_call = fake_user
reset()

# sampling: Qwen's maker's settings for thinking off from models.yaml, checked against what the server logs; Gemma unchanged
QWEN_SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0, "presence_penalty": 1.5}
reset()
check("qwen: a full turn with its options", turn(limit=2) == T.WORK_LEFT and len(recs()) == 2)
check("qwen: every request carries its options", all({k: b["options"][k] for k in QWEN_SAMPLING} == QWEN_SAMPLING for b in sent))
check("qwen: the size, cap, seed and mmap settings still win", all(b["options"]["num_ctx"] == 16384 and
      b["options"]["num_predict"] == T.NUM_PREDICT and b["options"]["use_mmap"] is True for b in sent))
r = json.loads(recs()[0].read_text())
check("qwen: each reply records the sampler the server used", all(c["sampling"] == {k: float(v) for k, v in QWEN_SAMPLING.items()}
      for c in r["target_calls"]))
gemma_out = tmp / "data/runs/test/gemma4-e4b"
check("gemma: a full turn", turn(limit=2, target="gemma4-e4b") == T.WORK_LEFT and len(list(gemma_out.glob("s*.json"))) == 2)
check("gemma: the request options are as before, nothing added",
      all(set(b["options"]) == {"num_ctx", "num_predict", "seed", "use_mmap"} for b in sent))
g = json.loads(sorted(gemma_out.glob("s*.json"))[0].read_text())
check("gemma: its records keep the earlier shape", all("sampling" not in c for c in g["target_calls"])
      and set(g["target_calls"][0]) == {"reply", "seed", "num_ctx", "num_predict", "think", "input_tokens", "output_tokens",
                                        "stop_reason", "thinking_chars", "seconds"})
mode["sampler"] = "none"
check("gemma: needs no sampler line", turn(limit=1, target="gemma4-e4b") == T.WORK_LEFT)
reset(); mode["sampler"] = "wrong"
check("qwen: a sampler other than asked for stops the run", turn(limit=1) == T.SERVER_CHANGED and not recs())
reset(); mode["sampler"] = "none"
check("qwen: no sampler line in the log stops the run", turn(limit=1) == T.SERVER_CHANGED and not recs())
reset()
qwen_cfg = T.target_cfg("qwen3-8b")
qwen_cfg["options"] = {**QWEN_SAMPLING, "num_ctx": 2048}
check("an option outside the sampling five is refused", turn(limit=1) == 2 and not sent)
# past run_turn's guard, the size, cap, seed and mmap settings still win over a target's options
qwen_cfg["options"] = {**QWEN_SAMPLING, "num_ctx": 2048, "num_predict": 10, "seed": 1, "use_mmap": False}
T.current.clear(); T.current.update(version="s01_c04", target="qwen3-8b", tried=0, calls=[])
T.turn_state["ctx"] = 0
J.OLLAMA_LOG.parent.mkdir(parents=True, exist_ok=True); J.OLLAMA_LOG.touch()
sent.clear(); mode["sampler"] = "log"
try:
    T.local_call(qwen_cfg, [{"role": "user", "content": "hello"}])
except SystemExit:
    pass
o = sent[0]["options"] if sent else {}
check("the fixed settings win over options", o.get("num_ctx") == 16384 and o.get("num_predict") == T.NUM_PREDICT
      and o.get("seed") == T.seed_for("s01_c04", "qwen3-8b", 0, 0) and o.get("use_mmap") is True)
T.current.clear()
qwen_cfg["options"] = dict(QWEN_SAMPLING)
check("sampler_used reads the real log's block", T.sampler_used(
    b"sampler params: \n\trepeat_last_n = 64, repeat_penalty = 1.000, frequency_penalty = 0.000, presence_penalty = 1.500\n"
    b"\tdry_multiplier = 0.000, dry_base = 1.750\n\ttop_k = 20, top_p = 0.800, min_p = 0.000, xtc_probability = 0.000, "
    b"xtc_threshold = 0.100, typical_p = 1.000, top_n_sigma = -1.000, temp = 0.700") ==
    {"presence_penalty": 1.5, "top_k": 20.0, "top_p": 0.8, "min_p": 0.0, "temperature": 0.7})
reset()

# the identification test reads these targets
import ident  # noqa: E402
check("ident.py knows both local targets", {"qwen3-8b", "gemma4-e4b"} <= set(ident.TARGET_NAMES))

shutil.rmtree(tmp)
print("failures:", fails)
sys.exit(1 if fails else 0)
