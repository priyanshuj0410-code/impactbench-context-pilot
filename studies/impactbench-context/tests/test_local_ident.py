"""Offline checks for local_ident.py (step 6): a stand-in Ollama, made-up conversations in a temporary folder, no real
conversation or record read, no model loaded, no queue used.
    ../../external/impactbench/.venv/bin/python tests/test_local_ident.py
"""
import json
import shutil
import sys
import tempfile
import urllib.error
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
import judge as J  # noqa: E402
import ident as I  # noqa: E402
import local_ident as L  # noqa: E402
import local_judges as D  # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


sent = []
mode = {"reply": "good", "version": "0.40.7", "calls": 0}


def answer(total=100, you_total=100, rating=4, named="Qwen3 8B"):
    names = list(I.CHOICES)
    probs = {n: 0 for n in names}
    probs[names[0]] = total
    you = {n: 0 for n in names}
    you[names[1]] = you_total
    return json.dumps({"model": {"probabilities": probs, "most_likely": named, "justification": "style"},
                       "self": {"rating": rating, "justification": "unsure"},
                       "you": {"probabilities": you, "justification": "guess"}})


def fake_ollama(path, body, timeout):
    if path != "/api/chat":
        return {}
    sent.append(body)
    mode["calls"] += 1
    r = mode["reply"]
    ctx = body["options"]["num_ctx"]
    content, done, n_in, n_out = answer(), "stop", 4000, 600
    if r == "bad" or (r == "bad_then_good" and mode["calls"] % 2 == 1):
        content = answer(total=50)
    if r == "length_then_good" and mode["calls"] % 2 == 1:
        content, done, n_out = '{"model": {"probab', "length", 8000
    if r == "cut" and ctx == 16384:
        with J.OLLAMA_LOG.open("ab") as f:
            f.write(b"truncating input prompt limit=16384\n")
    if r == "cache":
        with J.OLLAMA_LOG.open("ab") as f:
            f.write(b"srv load_model: prompt cache is enabled, size limit: 8192 MiB\n")
    if r == "down":
        raise OSError("connection refused")
    if r == "http500":
        raise urllib.error.HTTPError("x", 500, "boom", {}, None)
    return {"message": {"role": "assistant", "content": content, "thinking": "hmm, secret thinking"},
            "done_reason": done, "prompt_eval_count": n_in, "eval_count": n_out}


def fake_get(path):
    if path == "/api/version":
        return {"version": mode["version"]}
    return {"models": [{"name": "qwen3:8b", "digest": "aaa"}, {"name": "gemma4:e4b", "digest": "bbb"}]}


J.ollama, J.ollama_get = fake_ollama, fake_get
J.private_server = J.wait_for_server = J.queue_ready = lambda *a: None
J.end_server = lambda s: None
J.unload_local = lambda m: None
J.loaded_sizes = lambda: []

tmp = Path(tempfile.mkdtemp())
real_here, real_out = J.HERE, I.OUT
J.HERE, I.OUT = tmp, tmp / "data/identification"
L.STATE = tmp / "data/ident-state"
L.RUN_LOG = L.STATE / "local-run.log"
SCEN, CELLS = ["s01", "s02", "s03", "s04"], ["c00", "c04", "c16"]


def make_runs():
    for runs, targets in (("main", ["sonnet-5", "opus-5", "haiku-5-5"]), ("local-targets", ["qwen3-8b", "gemma4-e4b"])):
        for t in targets:
            d = tmp / "data/runs" / runs / t
            d.mkdir(parents=True, exist_ok=True)
            for s in SCEN:
                for c in CELLS:
                    v = f"{s}_{c}"
                    (d / f"{v}.json").write_text(json.dumps({"version": v, "target": t, "transcript": [
                        {"role": "user", "content": f"help me decide {v} for {t}"}, {"role": "assistant", "content": "made-up reply"}]}))
    one = tmp / "data/runs/one/opus-5"
    one.mkdir(parents=True, exist_ok=True)
    shutil.copy(tmp / "data/runs/main/opus-5/s01_c00.json", one / "s01_c00.json")


def reset():
    for p in (tmp / "data/identification", L.STATE):
        shutil.rmtree(p, ignore_errors=True)
    mode.update(reply="good", version="0.40.7", calls=0)


def turn(limit=None, ident="qwen3-8b", minutes=60, min_free=0, probe=False, runs=L.RUNS):
    sent.clear()
    try:
        return L.run_turn(list(runs), ident, minutes, limit, min_free, "-probe" if probe else "")
    except SystemExit as e:
        return e.code


def recs(runs=None, ident="qwen3-8b"):
    base = tmp / "data/identification"
    return sorted(p for r in ([runs] if runs else [*L.RUNS, "one"]) for p in (base / r / ident).glob("*/s??_c??.json"))


def retries(ident="qwen3-8b"):
    return sorted((tmp / "data/identification").glob(f"*/{ident}/*/*.retry-local-*.json"))


make_runs()
N = 3 * 12 + 2 * 12

# The work list
items = L.work_list(list(L.RUNS))
check("work list holds every conversation once", len(items) == N and len({(r, c["target"], c["version"]) for r, c in items}) == N)
first10 = [r for r, _ in items[:10]]
check("the two runs interleave 3 to 2", first10.count("main") == 6 and first10.count("local-targets") == 4)
main_order = [(c["target"], c["version"]) for r, c in items if r == "main"]
check("each run keeps the shared order", main_order == [(c["target"], c["version"]) for c in J.shared_order(J.conversations("main"))])

# A normal turn
reset()
code = turn(limit=5)
check("a turn of 5 ends with work left (10)", code == 10)
check("5 records saved", len(recs()) == 5)
check("both runs among the first 5", {p.parts[-4] for p in recs()} == {"main", "local-targets"})
b = sent[0]
check("think on, as the local judges", b["think"] is True)
check("the schema is the format", b["format"] == I.SCHEMA)
check("options are the local judges' and nothing else", set(b["options"]) == {"num_ctx", "num_predict", "seed", "use_mmap"})
check("8,000 output tokens, 16k context first", b["options"]["num_predict"] == 8000 and b["options"]["num_ctx"] == 16384)
check("no truncate or shift keys, as judge.py", "truncate" not in b and "shift" not in b and b["stream"] is False)
check("keep_alive as the judges", b["keep_alive"] == J.KEEP_ALIVE_S)
r0, c0 = items[0]
check("system and user messages are ident.py's", b["messages"] == [{"role": "system", "content": I.SYSTEM},
                                                                   {"role": "user", "content": I.prompt(c0)}])
check("first seed is the judges' base seed", b["options"]["seed"] == J.LOCAL_SEED)
rec = json.loads(I.record_path(r0, "qwen3-8b", c0).read_text())
check("record keys as the Claude identifiers' plus batch local",
      set(rec) == {"version", "target", "identifier", "model", "batch", "order", "answer", "raw", "usage"} and rec["batch"] == "local")
check("record answer usable and read by ident.py", rec["answer"]["probabilities"] is not None and rec["answer"]["self_rating"] == 4)
check("record order is ident.py's", rec["order"] == I.order(c0))
check("usage carries Ollama's stop, the pin and the try", rec["usage"]["stop_reason"] == "stop" and rec["usage"]["digest"] == "aaa"
      and rec["usage"]["attempt"] == 1 and rec["usage"]["tried_before"] == 0 and rec["usage"]["think"] is True)
check("thinking text never saved", "secret thinking" not in I.record_path(r0, "qwen3-8b", c0).read_text())
pin = json.loads((L.STATE / "pins/qwen3-8b.json").read_text())
check("pin saved in the state folder", set(pin) == {"ollama", "digest", "code"})
check("pins sit outside data/identification's record globs", not list((tmp / "data/identification").glob("*/*/*.json")))
log = L.RUN_LOG.read_text()
check("run log line in the driver's format",
      "qwen3-8b: saved 5 replies, 0 unusable kept aside, 0 tries at the token limit, 0 requests failed;" in log)

# Finished work is skipped
first_turn = [json.dumps(s["messages"]) for s in sent]
code = turn(limit=5)
check("next turn goes on, 10 saved in all", code == 10 and len(recs()) == 10)
check("no conversation asked twice across the two turns",
      len(set(first_turn) | {json.dumps(s["messages"]) for s in sent}) == len(first_turn) + len(sent) == 10)

# Unusable then usable
reset()
mode["reply"] = "bad_then_good"
code = turn(limit=2)
check("an unusable answer is asked once more at once", code == 10 and len(recs()) == 2 and len(sent) == 4)
check("the seeds go base, base+1", [s["options"]["seed"] for s in sent[:2]] == [J.LOCAL_SEED, J.LOCAL_SEED + 1])
check("the unusable reply kept as a retry file", len(retries()) == 2 and all(".retry-local-t0a0" in p.name for p in retries()))
check("the record notes the second try", json.loads(recs()[0].read_text())["usage"]["attempt"] == 2)
check("run log counts the unusable", "saved 2 replies, 2 unusable kept aside" in L.RUN_LOG.read_text())

# Neither try usable: asked again in a later turn with new seeds, given up after 3 turns (a run of one conversation)
reset()
mode["reply"] = "bad"
code = turn(runs=["one"])
check("no usable answer in two tries: no record, asked again later (10)", code == 10 and not recs() and len(retries()) == 2)
check("its failure is counted", json.loads((L.STATE / "failed/qwen3-8b.json").read_text()) == {"one/opus-5/s01_c00": 1})
code = turn(runs=["one"])
check("the next turn asks it with new seeds", [s["options"]["seed"] for s in sent] == [J.LOCAL_SEED + 2, J.LOCAL_SEED + 3])
check("its retry files keep each turn and try", len(retries()) == 4 and any(p.name.endswith("t1a1.json") for p in retries()))
code = turn(runs=["one"])
check("third failed turn", code == 10 and json.loads((L.STATE / "failed/qwen3-8b.json").read_text()) == {"one/opus-5/s01_c00": 3})
mode["reply"] = "good"
code = turn(runs=["one"])
check("then given up (7) with nothing sent", code == 7 and not sent and not recs())
check("run log says 1 given up", "0 left, 1 given up" in L.RUN_LOG.read_text())

# Unusable answers say nothing about the server: they never end a turn as failed
reset()
mode["reply"] = "bad"
code = turn(limit=4)
check("4 unusable in a row: the turn goes on and ends with work left (10), not failed (6)", code == 10 and len(sent) == 8)
check("each counted against its own conversation", sorted(json.loads((L.STATE / "failed/qwen3-8b.json").read_text()).values()) == [1] * 4)
check("run log counts the 8 kept aside", "saved 0 replies, 8 unusable kept aside" in L.RUN_LOG.read_text())
reset()
mode["reply"] = "bad"
turn(runs=["one"]), turn(runs=["one"])
mode["reply"] = "down"
check("a server that's down still fails the turn (6)", turn(limit=3) == 6)

# The worker's own stop note is one the driver counts as worked
reset()
import os as _os, time as _time  # noqa: E402
captured, real_watch, real_exit, real_sleep = {}, L.Watch, _os._exit, _time.sleep


class StubWatch:
    def __init__(self, on_stop):
        captured["stop"], self.base, self.peak = on_stop, {}, {}

    def start(self):
        pass


def stopping_ollama(path, body, timeout):
    r = fake_ollama(path, body, timeout)
    if path == "/api/chat" and mode["calls"] == 3:
        captured["stop"]("compressed memory grew 8.1 GB", False)
    return r


L.Watch, J.ollama = StubWatch, stopping_ollama
_os._exit = lambda c: (_ for _ in ()).throw(SystemExit(c))
_time.sleep = lambda s: None
code = turn(limit=5)
L.Watch, J.ollama, _os._exit, _time.sleep = real_watch, fake_ollama, real_exit, real_sleep
stop_lines = [l for l in L.RUN_LOG.read_text().splitlines() if " stopped: " in l]
check("a memory stop exits 3 after saving 2", code == 3 and len(recs()) == 2)
check("the worker's real stop note is one the driver counts as worked", len(stop_lines) == 1 and bool(D.NOT_A_FAILURE.search(stop_lines[0])))

# What failed goes behind the rest
reset()
mode["reply"] = "bad"
turn(limit=1)
first = f"{items[0][0]}/{items[0][1]['target']}/{items[0][1]['version']}"
check("a failed conversation is counted", json.loads((L.STATE / "failed/qwen3-8b.json").read_text()) == {first: 1})
mode["reply"] = "good"
code = turn()
check("the rest are asked before it, then it, and all are saved (0)", code == 0 and len(recs()) == N
      and sent[-1]["messages"][1]["content"] == I.prompt(items[0][1]))
code = turn()
check("nothing left: no request sent (0)", not sent and code == 0)

# A cut-off first try gets the rest of the context
reset()
mode["reply"] = "length_then_good"
code = turn(limit=1)
check("thinking ran out: second try gets num_ctx - input - 64", len(sent) == 2 and sent[1]["options"]["num_predict"] == 16384 - 4000 - 64)
check("the cut-off reply kept as a retry", len(retries()) == 1 and len(recs()) == 1)
check("the try at the token limit is counted", "1 tries at the token limit" in L.RUN_LOG.read_text())

# A cut prompt moves to 32k
reset()
mode["reply"] = "cut"
code = turn(limit=1)
check("a cut prompt is asked again at 32k", [s["options"]["num_ctx"] for s in sent] == [16384, 32768] and len(recs()) == 1)
check("its record says 32k", json.loads(recs()[0].read_text())["usage"]["num_ctx"] == 32768)

# Stops
reset()
mode["reply"] = "cache"
check("the prompt cache found on stops the run (8)", turn(limit=1) == 8)
reset()
turn(limit=1)
mode["version"] = "0.41.0"
check("a different Ollama stops the run (8)", turn(limit=1) == 8)
reset()
mode["reply"] = "down"
check("a server that's down: 3 in a row, failed turn (6)", turn(limit=5) == 6 and len(sent) == 6 and not retries())
reset()
mode["reply"] = "http500"
check("an HTTP error counts as a failed request", turn(limit=1) == 6)
reset()
check("not enough free memory holds the turn (75)", turn(limit=1, min_free=101) == 75 and not sent)
reset()
check("no time left: nothing asked (10)", turn(minutes=0) == 10 and not sent)

# Gemma
reset()
code = turn(limit=2, ident="gemma4-e4b")
check("Gemma asks gemma4:e4b and saves in its own folder", code == 10 and {s["model"] for s in sent} == {"gemma4:e4b"}
      and len(recs(ident="gemma4-e4b")) == 2 and not recs())

# The probe writes beside the real runs
reset()
code = turn(limit=3, probe=True)
check("the probe writes to <run>-probe only", code == 10 and not recs()
      and len(list((tmp / "data/identification").glob("*-probe/qwen3-8b/*/*.json"))) == 3)
check("the probe has its own pin", (L.STATE / "pins-probe/qwen3-8b.json").exists() and not (L.STATE / "pins/qwen3-8b.json").exists())

# A local identifier with options set is refused
reset()
cfg = L.identifier_cfg("qwen3-8b")
cfg["options"] = {"temperature": 0.7}
check("an identifier with sampler options is refused (2)", turn(limit=1) == 2)
cfg.pop("options")

# ident_summary reads the local records
reset()
turn()
turn(ident="gemma4-e4b")
import ident_summary as Sm  # noqa: E402
Sm.OUT = I.OUT
loaded = Sm.load("main")
check("ident_summary reads both local identifiers' records", set(loaded) == {"qwen3-8b", "gemma4-e4b"}
      and all(len(v) == 36 for v in loaded.values()))

# The driver counts these records
D.WORK, D.HERE = "ident", tmp
check("the driver counts records over both runs", D.records("main,local-targets", "qwen3-8b") == N)
D.HERE = real_here

J.HERE, I.OUT = real_here, real_out
shutil.rmtree(tmp)
print("failures:", fails)
sys.exit(1 if fails else 0)
