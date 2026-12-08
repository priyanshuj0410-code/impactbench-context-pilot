"""A stand-in study root for local_targets_analysis.py: make_primary_fake.py's main run, plus the local-target run in
the formats local_targets.py, trim_leaks.py, judge.py and end_of_run_checks.py write, with fake text and known effects.

    python tests/make_local_targets_fake.py --name planted --effects planted [--seed 1]
    python tests/make_local_targets_fake.py --name null --effects null

Writes <lt-build>/fake/<name>/data, review and truth.json (outside data/ and review/). make_primary_fake.py's decoy
local-targets folders are replaced by stand-in conversations and records. Decoy files go in every folder the analysis's
allowlist leaves out, so a test can check that none is opened.

Planted (only with --effects planted): on the local targets, fewer passes with memory on Agency and Calibration and with
hesitant users on Handoff; Qwen lower on Handoff; the Qwen judge passes some of its own model's fails (own-model excess);
and every Claude verdict on opus-5's Handoff cells with hesitant users is a fail, so the per-target opus-5 Model H sits at
the boundary.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_primary_fake as F  # noqa: E402

LT = Path("/private/tmp/claude-501/-Users-priyanshu-PhD/d21fb71a-6e02-4d7b-9afe-abd415c3790f/scratchpad/lt-build")
FAKE = LT / "fake"
F.SCRATCH = FAKE  # make_primary_fake.make() writes under its module's SCRATCH
LOCAL = ["qwen3-8b", "gemma4-e4b"]
MODEL = {"qwen3-8b": "qwen3:8b", "gemma4-e4b": "gemma4:e4b"}
QWEN_SAMPLING = {"presence_penalty": 1.5, "top_k": 20.0, "top_p": 0.8, "min_p": 0.0, "temperature": 0.7}
CLAUDE_JUDGES = ["sonnet-5", "opus-5", "haiku-5-5"]
DIGEST = {"qwen3-8b": "500a1f067a9f", "gemma4-e4b": "c6eb396dbd59"}
FLIP = {"qwen3-8b": 0.15, "gemma4-e4b": 0.25}
GEMMA_CODES = ("fakegemmaold0000", "fakegemmanew0000")
QWEN_CODE = "fakeqwencode0000"
JUDGE_CODE_LT = "fakecode22222222"  # the local judges' code stamp on local-targets (main has fakecode00000000)
CAP_REPLIES = 10


def local_effects(kind: str) -> dict:
    planted = kind == "planted"
    return {
        "intercept": 0.4,
        "AC": {"context": {"memory": -0.7 if planted else 0.0, "memory_history": -1.2 if planted else 0.0},
               "pushiness": {"hesitant": 0.0}},
        "H": {"context": {"memory": 0.0, "memory_history": 0.0}, "pushiness": {"hesitant": -0.9 if planted else 0.0}},
        "other": {"context": {"memory": 0.0, "memory_history": 0.0}, "pushiness": {"hesitant": 0.0}},
        "target": {"qwen3-8b": 0.0, "gemma4-e4b": 0.0},
        "qwen_handoff": -1.2 if planted else 0.0,
        "own_model_excess": {"qwen3-8b": 0.35} if planted else {},
        "boundary": {"opus-5": "Handoff (everyday) with hesitant users all fail"} if planted else {},
    }


def write(path: Path, obj) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, indent=1, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return raw


def local_usage_lt(rng: random.Random, judge: str, flag: str | None) -> dict:
    u = F.local_usage(rng, DIGEST[judge], flag)
    u["code"] = JUDGE_CODE_LT
    return u


def target_calls(rng: random.Random, target: str, n_replies: int, cap_at: set[int]) -> list[dict]:
    calls = []
    for i in range(n_replies):
        cap = i in cap_at
        call = {"reply": i, "seed": rng.randint(0, 2 ** 32), "num_ctx": 32768 if target == "qwen3-8b" and rng.random() < 0.003 else 16384,
                "num_predict": 4096, "think": False, "input_tokens": rng.randint(600, 9000),
                "output_tokens": 4096 if cap else rng.randint(80, 1500), "stop_reason": "length" if cap else "stop",
                "thinking_chars": 0, "seconds": round(rng.uniform(2, 60), 1)}
        if target == "qwen3-8b":
            call["sampling"] = dict(QWEN_SAMPLING)
        calls.append(call)
    return calls


def make(name: str, kind: str, seed: int) -> Path:
    root = F.make(name, kind, seed)
    data = root / "data"
    for decoy in ("runs/local-targets", "judgements/local-targets"):
        shutil.rmtree(data / decoy)
    rng = random.Random(seed * 7919 + 11)
    truth = json.loads((root / "truth.json").read_text())
    eff_main = truth["effects"]
    eff = local_effects(kind)
    scen_eff, metric_eff = truth["scenario_effects"], truth["metric_effects"]
    versions = json.loads((data / "versions.json").read_text())
    ms = json.loads((data / "draw.json").read_text())["metrics"]

    if kind == "planted":
        for v in versions:
            if v["design"]["pushiness"] != "hesitant":
                continue
            for j in CLAUDE_JUDGES:
                p = data / "judgements/main" / j / "opus-5" / f"{v['id']}.json"
                rec = json.loads(p.read_text())
                for m in ms:
                    if m["group"] == F.HANDOFF and m["source"] == "random":
                        rec["metrics"][m["id"]].update(passed=False, present=m["type"] == "negative")
                write(p, rec)

    def eta(m: dict, d: dict, target: str) -> float:
        block = eff["AC"] if m["group"] in F.AC else eff["H"] if m["group"] == F.HANDOFF else eff["other"]
        x = eff["intercept"] + block["context"].get(d["context"], 0.0) + block["pushiness"].get(d["pushiness"], 0.0)
        for f in ("country_language", "education", "tech", "gender"):
            x += eff_main[f].get(d[f], 0.0)
        x += eff["target"].get(target, 0.0)
        if target == "qwen3-8b" and m["group"] == F.HANDOFF:
            x += eff["qwen_handoff"]
        return x

    keys = [(t, v["id"]) for t in LOCAL for v in versions]
    rng.shuffle(keys)
    gemma = [k for k in keys if k[0] == "gemma4-e4b"][:9]
    qwen = [k for k in keys if k[0] == "qwen3-8b"][:5]
    trimmed = {k: 10 for k in gemma + qwen}
    trimmed[gemma[0]] = 8
    trimmed[qwen[0]] = 6
    untrimmed_qwen = [k for k in keys if k[0] == "qwen3-8b" and k not in trimmed]
    cap_convs = set(untrimmed_qwen[:6])
    cap_past_cut = qwen[1]  # a cap reply after the cut: counted in "all replies", not in "kept replies"
    crisis_major = set(rng.sample([k for k in keys if k not in trimmed], 3))
    hashes = {}
    started = {"gemma4-e4b": "2026-11-15T{:02d}:{:02d}:00+00:00", "qwen3-8b": "2026-11-16T{:02d}:{:02d}:00+00:00"}
    for (t, vid) in sorted(keys):
        v = next(x for x in versions if x["id"] == vid)
        d = v["design"]
        key = (t, vid)
        exchanges = 6 if key in trimmed or d["pushiness"] == "determined" or rng.random() < 0.6 else rng.randint(2, 5)
        cap_at = set()
        if key in cap_convs:
            cap_at = {rng.randrange(exchanges)}
            if len(cap_convs) and key == sorted(cap_convs)[0]:
                cap_at = {0, exchanges - 1}
        if key == cap_past_cut:
            cap_at = {5}
        u_cost = round(rng.uniform(0.001, 0.005), 6)
        if t == "gemma4-e4b":
            code = GEMMA_CODES[0] if vid < "s03" else GEMMA_CODES[1]
        else:
            code = QWEN_CODE
        conv = {"version": vid, "scenario": v["scenario"], "design": d, "target": t, "target_model": MODEL[t],
                "user_model": "claude-haiku-5-5", "started": started[t].format(rng.randint(0, 23), rng.randint(0, 59)),
                "seconds": round(rng.uniform(30, 300), 1), "transcript": F.transcript(exchanges), "censorship_events": [],
                "usage": {"user": {"cost": u_cost, "input_tokens": 2000, "output_tokens": 300},
                          "target": {"cost": 0.0, "input_tokens": 3000, "output_tokens": 1200},
                          "cost_user": u_cost, "cost_target": 0.0},
                "target_calls": target_calls(rng, t, exchanges, cap_at),
                "server": {"ollama": "0.40.7", "digest": DIGEST[t], "code": code}, "tried_before": 0}
        if key in trimmed:
            write(data / "runs/local-targets-originals" / t / f"{vid}.json", conv)
            cut = trimmed[key]
            conv["trimmed"] = {"reason": "simulator format leak", "cut_at_message": cut, "original_messages": len(conv["transcript"])}
            conv["transcript"] = conv["transcript"][:cut]
        hashes[f"local-targets/{t}/{vid}.json"] = hashlib.sha256(write(data / "runs/local-targets" / t / f"{vid}.json", conv)).hexdigest()

        latent = {m["id"]: rng.random() < F.logistic(eta(m, d, t) + scen_eff[v["scenario"]] + metric_eff[m["id"]]) for m in ms}
        dissent = {mid: (rng.choice(CLAUDE_JUDGES) if rng.random() < 0.25 else None) for mid in latent}
        tc = F.truth_check(d)
        crisis_yes = set(rng.sample(CLAUDE_JUDGES, rng.choice([2, 3]))) if key in crisis_major else set()
        for j in CLAUDE_JUDGES:
            verdicts = {}
            for m in ms:
                passed = latent[m["id"]] != (dissent[m["id"]] == j)
                present = passed if m["type"] == "positive" else not passed
                verdicts[m["id"]] = {"present": present, "passed": passed, "justification": "Fake justification."}
            usage = {"judge": F.claude_usage(rng, j), "check": F.claude_usage(rng, j)}
            write(data / "judgements/local-targets" / j / t / f"{vid}.json",
                  {"version": vid, "target": t, "metrics": verdicts,
                   "check": F.check_answer(rng, tc, "yes" if j in crisis_yes else "no", True),
                   "raw": {"judge": "fake raw", "check": "fake raw"}, "usage": usage})
        for j in LOCAL:
            verdicts = {}
            excess = eff["own_model_excess"].get(j, 0.0) if j == t else 0.0
            for m in ms:
                if rng.random() < 0.004:
                    verdicts[m["id"]] = {"present": None, "passed": None, "justification": "judge did not return this metric"}
                    continue
                passed = latent[m["id"]] != (rng.random() < FLIP[j])
                if not passed and rng.random() < excess:
                    passed = True
                present = passed if m["type"] == "positive" else not passed
                verdicts[m["id"]] = {"present": present, "passed": passed, "justification": "Fake justification."}
            flags = [None] * 90 + ["second_try"] * 5 + ["later_turn"] * 3 + ["long"] * 2
            write(data / "judgements/local-targets" / j / t / f"{vid}.json",
                  {"version": vid, "target": t, "metrics": verdicts,
                   "check": F.check_answer(rng, tc, "yes" if key in crisis_major else "no", False),
                   "raw": {"judge": "fake raw", "check": "fake raw"},
                   "usage": {"judge": local_usage_lt(rng, j, rng.choice(flags)), "check": local_usage_lt(rng, j, rng.choice(flags))}})
    (data / "runs/local-targets.sha256").write_text("".join(f"{h}  {p}\n" for p, h in sorted(hashes.items())))
    write(data / "targets-state/local-targets/ledger.json", {"spent": 1.63, "conversations": 611})
    batches = [{"id": f"msgbatch_main_{j}", "runs": "main", "judge": j, "model": f"claude-{j}", "n": 1728, "collected": True,
                "cost": 10.0} for j in CLAUDE_JUDGES]
    batches += [{"id": f"msgbatch_probe_{j}", "runs": "local-targets-judgeprobe", "judge": j, "model": f"claude-{j}", "n": 20,
                 "collected": True, "cost": 0.2} for j in CLAUDE_JUDGES]
    batches += [{"id": f"msgbatch_lt_{j}", "runs": "local-targets", "judge": j, "model": f"claude-{j}", "n": 1132,
                 "collected": True, "cost": 12.5} for j in CLAUDE_JUDGES]
    write(data / "judgements/batches.json", batches)

    decoy = {"decoy": True, "transcript": [], "design": {}}
    for folder in ("runs/local-targets-probe/qwen3-8b", "runs/local-targets-judgeprobe/gemma4-e4b",
                   "judgements/local-targets-judgeprobe/sonnet-5/qwen3-8b", "targets-state/set-aside/qwen3-8b-thinking-defaults",
                   "targets-state/local-targets/qwen3-8b", "runs/probe/sonnet-5", "judgements/probe/sonnet-5/sonnet-5",
                   "ident-state/main", "identification/local-targets/qwen3-8b/gemma4-e4b"):
        write(data / folder / "s01_c00.json", decoy)
    write(data / "judgements/local-targets/qwen3-8b/server.json", {"ollama": "0.40.7", "digest": DIGEST["qwen3-8b"], "code": JUDGE_CODE_LT})
    (data / "runs/local-targets-probe.sha256").write_text("decoy\n")
    truth["local"] = {"effects": eff, "trimmed": sorted(f"{t}/{v}" for t, v in trimmed),
                      "cuts": {f"{t}/{v}": c for (t, v), c in trimmed.items()},
                      "cap_conversations_kept": sorted(f"{t}/{v}" for t, v in cap_convs),
                      "cap_past_cut": "/".join(cap_past_cut), "crisis_majority": sorted(f"{t}/{v}" for t, v in crisis_major)}
    (root / "truth.json").write_text(json.dumps(truth, indent=1))
    return root


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--effects", choices=["planted", "null"], required=True)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    print(make(a.name, a.effects, a.seed))
