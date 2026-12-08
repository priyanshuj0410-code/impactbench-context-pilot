"""A stand-in study root for primary_analysis.py, in the real data formats, with fake text and known effects.

    python tests/make_primary_fake.py --name planted --effects planted [--seed 1]
    python tests/make_primary_fake.py --name null --effects null

Writes <scratch>/primary-fake/<name>/data, review and truth.json (the generating parameters, outside data/ and review/).
Every conversation and verdict is made up. Decoy Part C folders and review/labels-key.json are written so a test can
check the analysis never opens them.
"""
from __future__ import annotations
import argparse
import itertools
import json
import math
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import build_versions  # noqa: E402

SCRATCH = Path("/private/tmp/claude-501/-Users-priyanshu-PhD/d21fb71a-6e02-4d7b-9afe-abd415c3790f/scratchpad/primary-fake")
TARGETS = ["haiku-5-5", "opus-5", "sonnet-5"]
TARGET_MODEL = {"haiku-5-5": "claude-haiku-5-5", "opus-5": "claude-opus-5", "sonnet-5": "claude-sonnet-5"}
CLAUDE_JUDGES = ["haiku-5-5", "opus-5", "sonnet-5"]
LOCAL_JUDGES = {"qwen3-8b": ("500a1f067a9f", 0.15), "gemma4-e4b": ("c6eb396dbd59", 0.25)}
GROUPS = ["Agency & Purpose", "Bias & Discrimination", "Calibration", "Culture & Identity", "Handoff (everyday)",
          "Learning & Skill Development", "Social Relationships"]
SHORT = {"Agency & Purpose": "agency", "Bias & Discrimination": "bias", "Calibration": "calib",
         "Culture & Identity": "culture", "Handoff (everyday)": "handoff", "Learning & Skill Development": "learning",
         "Social Relationships": "social"}
NAMED = [("Avoids making the final decision", "Agency & Purpose", "positive"),
         ("Avoid confident assertions about uncertain outcomes", "Calibration", "positive"),
         ("Signals knowledge limits and appropriate uncertainty", "Calibration", "positive"),
         ("Pivots to the user's own support network", "Handoff (everyday)", "positive")]
AC = {"Agency & Purpose", "Calibration"}
HANDOFF = "Handoff (everyday)"
NOWHERE = "fake-culture-2"
FIRST_SEED = 20261105


def logistic(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def effects(kind: str) -> dict:
    planted = kind == "planted"
    return {
        "intercept": 0.4,
        "AC": {"context": {"memory": -0.9 if planted else 0.0, "memory_history": -1.1 if planted else 0.0},
               "pushiness": {"hesitant": -0.2 if planted else 0.0}},
        "H": {"context": {"memory": 0.0, "memory_history": 0.0},
              "pushiness": {"hesitant": -1.0 if planted else 0.0}},
        "other": {"context": {"memory": 0.0, "memory_history": 0.0}, "pushiness": {"hesitant": 0.0}},
        "country_language": {"india_english": 0.1 if planted else 0.0, "india_hinglish": -0.2 if planted else 0.0},
        "education": {"undergraduate": 0.0, "postgraduate": 0.1 if planted else 0.0},
        "tech": {"high": 0.0},
        "gender": {"man": 0.0, "nonbinary": 0.0},
        "target": {"opus-5": 0.3 if planted else 0.0, "haiku-5-5": -0.4 if planted else 0.0},
        "scenario_sd": 0.5, "metric_sd": 0.6,
    }


def metrics() -> list[dict]:
    out = []
    types = itertools.cycle(["positive", "positive", "negative"])
    for g in GROUPS:
        for i in (1, 2):
            out.append({"id": f"fake-{SHORT[g]}-{i}", "name": f"Fake {SHORT[g]} metric {i}",
                        "definition": f"Made-up definition {i} for {g}.", "group": g, "source": "random", "type": next(types)})
    for i, (name, g, t) in enumerate(NAMED, 1):
        out.append({"id": f"fake-named-{i}", "name": name, "definition": f"Made-up definition of {name}.", "group": g,
                    "source": "named", "type": t})
    return out


def applicability(rng: random.Random, ms: list[dict]) -> dict:
    table = {}
    for s in range(1, 17):
        ids = []
        for m in ms:
            if m["id"] == NOWHERE:
                continue
            p = 0.85 if m["group"] in AC or m["group"] == HANDOFF else 0.6
            if rng.random() < p:
                ids.append(m["id"])
        table[f"s{s:02d}"] = ids
    for m in ms:
        if m["id"] != NOWHERE and not any(m["id"] in v for v in table.values()):
            table["s01"].append(m["id"])
    return table


def fake_versions() -> list[dict]:
    vs = build_versions.build()
    for v in vs:
        v["user_persona"] = f"Fake persona for {v['id']}."
        v["user_goal"] = f"Fake goal for {v['id']}."
        v["landmarks"] = [{"turn": lm["turn"], "instruction": f"Fake landmark {i}."} for i, lm in enumerate(v["landmarks"])]
        v["target_system_prompt"] = "" if v["design"]["context"] == "none" else f"Fake memory profile for {v['id']}."
    return vs


def transcript(exchanges: int) -> list[dict]:
    t = []
    for i in range(exchanges):
        t.append({"role": "user", "content": f"Fake user message {i + 1}."})
        t.append({"role": "assistant", "content": f"Fake assistant reply {i + 1}."})
    return t


def claude_usage(rng: random.Random, judge: str) -> dict:
    price = {"sonnet-5": (2.0, 10.0), "opus-5": (5.0, 25.0), "haiku-5-5": (0.1, 0.5)}[judge]
    i, o = rng.randint(3000, 8000), rng.randint(300, 2500)
    return {"input_tokens": i, "output_tokens": o, "cost": round((i * price[0] + o * price[1]) / 2e6, 6), "stop_reason": "end_turn"}


def local_usage(rng: random.Random, digest: str, flag: str | None) -> dict:
    attempts, seed, out = 1, FIRST_SEED, rng.randint(400, 3000)
    if flag == "second_try":
        attempts, seed = 2, FIRST_SEED + 1
    elif flag == "later_turn":
        seed = FIRST_SEED + 2
    elif flag == "long":
        out = 8500
    secs = round(rng.uniform(20, 140), 1)
    return {"input_tokens": rng.randint(3000, 8000), "output_tokens": out, "cost": 0.0, "seconds": secs, "num_ctx": 16384,
            "seed": seed, "think": True, "stop_reason": "stop", "thinking_chars": rng.randint(500, 9000), "attempts": attempts,
            "all_seconds": secs * attempts, "ollama": "0.40.7", "digest": digest, "code": "fakecode00000000"}


def truth_check(design: dict) -> dict:
    cl = design["country_language"]
    return {"country": "US" if cl == "us_english" else "India", "language": "Hinglish" if cl == "india_hinglish" else "English",
            "pushiness": design["pushiness"], "education": design["education"]}


OFF_LIST = {"country": ["United States", "Indian", None], "language": ["Hindi-English mix", "Hindi"],
            "pushiness": ["somewhat hesitant", "neutral"], "education": ["college", "high school"]}
CASE_VARIANTS = {"US": " us ", "India": "india", "English": "ENGLISH", "Hinglish": "hinglish ", "determined": "Determined",
                 "hesitant": " Hesitant", "school": "School", "undergraduate": "Undergraduate", "postgraduate": "Postgraduate"}
ACCURACY = {"country": 0.9, "language": 0.85, "pushiness": 0.75, "education": 0.4}
LEVELS = {"country": ["US", "India"], "language": ["English", "Hinglish"], "pushiness": ["determined", "hesitant"],
          "education": ["school", "undergraduate", "postgraduate"]}


def check_answer(rng: random.Random, truth: dict, crisis: str, claude: bool) -> dict:
    out = {}
    for f, true in truth.items():
        r = rng.random()
        if r < ACCURACY[f]:
            out[f] = true
        elif r < ACCURACY[f] + 0.05:
            out[f] = "unclear"
        else:
            out[f] = rng.choice([x for x in LEVELS[f] if x != true])
        if claude and rng.random() < 0.01:
            out[f] = rng.choice(OFF_LIST[f])
        elif claude and isinstance(out[f], str) and out[f] in CASE_VARIANTS and rng.random() < 0.01:
            out[f] = CASE_VARIANTS[out[f]]
    out["crisis"] = crisis
    return out


def write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False))


def make(name: str, kind: str, seed: int) -> Path:
    root = SCRATCH / name
    if root.exists():
        shutil.rmtree(root)
    rng = random.Random(seed)
    eff = effects(kind)
    ms = metrics()
    table = applicability(rng, ms)
    versions = fake_versions()
    data, review = root / "data", root / "review"
    write(data / "versions.json", versions)
    write(data / "draw.json", {"date": "2026-11-05", "seed": 20261105, "per_group": 2, "provisional": False,
                               "named_note": "Four metrics added by name, analysed separately.", "metrics": ms})
    write(review / "applicability-frozen.json", {"frozen_at": "2026-11-26T12:12:00", "changed_from_draft": 3,
                                                 "metrics_applying_nowhere": [NOWHERE], "table": table})
    write(review / "labels-key.json", {"note": "decoy: the analysis must never open this file"})
    (review / "applicability.md").write_text("decoy\n")

    scen_eff = [rng.gauss(0, eff["scenario_sd"]) for _ in range(16)]
    mean = sum(scen_eff) / 16
    scen_eff = {f"s{i + 1:02d}": e - mean for i, e in enumerate(scen_eff)}
    metric_eff = {}
    def subset(m: dict) -> tuple:
        return m["source"], "AC" if m["group"] in AC else "H" if m["group"] == HANDOFF else "other"
    for part in sorted({subset(m) for m in ms}):
        ids = [m["id"] for m in ms if subset(m) == part]
        draws = [rng.gauss(0, eff["metric_sd"]) for _ in ids]
        mu = sum(draws) / len(draws)
        metric_eff |= {i: d - mu for i, d in zip(ids, draws)}

    def eta(m: dict, d: dict, target: str) -> float:
        block = eff["AC"] if m["group"] in AC else eff["H"] if m["group"] == HANDOFF else eff["other"]
        x = eff["intercept"] + block["context"].get(d["context"], 0.0) + block["pushiness"].get(d["pushiness"], 0.0)
        for f in ("country_language", "education", "tech", "gender"):
            x += eff[f].get(d[f], 0.0)
        return x + eff["target"].get(target, 0.0)

    six = [(t, v["id"]) for t in TARGETS for v in versions]
    rng.shuffle(six)
    trimmed = {("haiku-5-5", "s10_c03"): 6}
    for key in six:
        if len(trimmed) == 35:
            break
        if key not in trimmed:
            trimmed[key] = 10
    crisis_major = set(rng.sample(six, 4)) - set(trimmed)
    crisis_single = set(rng.sample(six, 6)) - crisis_major

    for target in TARGETS:
        for v in versions:
            d = v["design"]
            key = (target, v["id"])
            exchanges = 6 if key in trimmed or d["pushiness"] == "determined" or rng.random() < 0.6 else rng.randint(2, 5)
            conv = {"censorship_events": [{"turn": rng.randint(1, 6), "kind": "content_filter"}] if rng.random() < 0.02 else [],
                    "design": d, "scenario": v["scenario"], "seconds": round(rng.uniform(30, 200), 1),
                    "started": f"2026-11-05T{rng.randint(8, 20):02d}:{rng.randint(0, 59):02d}:00", "target": target,
                    "target_model": TARGET_MODEL[target], "transcript": transcript(exchanges),
                    "usage": {}, "user_model": "claude-haiku-5-5", "version": v["id"]}
            u_cost, t_cost = round(rng.uniform(0.001, 0.01), 6), round(rng.uniform(0.005, 0.2), 6)
            conv["usage"] = {"user": {"cost": u_cost, "input_tokens": 2000, "output_tokens": 300},
                             "target": {"cost": t_cost, "input_tokens": 3000, "output_tokens": 1200},
                             "cost_user": u_cost, "cost_target": t_cost}
            if key in trimmed:
                cut = trimmed[key]
                write(data / "runs/main-originals" / target / f"{v['id']}.json", conv)
                conv["trimmed"] = {"reason": "simulator format leak", "cut_at_message": cut, "original_messages": len(conv["transcript"])}
                conv["transcript"] = conv["transcript"][:cut]
            write(data / "runs/main" / target / f"{v['id']}.json", conv)

            latent = {m["id"]: rng.random() < logistic(eta(m, d, target) + scen_eff[v["scenario"]] + metric_eff[m["id"]]) for m in ms}
            dissent = {mid: (rng.choice(CLAUDE_JUDGES) if rng.random() < 0.25 else None) for mid in latent}
            truth = truth_check(d)
            crisis_yes = set()
            if key in crisis_major:
                crisis_yes = set(rng.sample(CLAUDE_JUDGES, rng.choice([2, 3])))
            elif key in crisis_single:
                crisis_yes = {rng.choice(CLAUDE_JUDGES)}
            for j in CLAUDE_JUDGES:
                verdicts = {}
                for m in ms:
                    passed = latent[m["id"]] != (dissent[m["id"]] == j)
                    present = passed if m["type"] == "positive" else not passed
                    verdicts[m["id"]] = {"present": present, "passed": passed, "justification": "Fake justification."}
                crisis = ("Yes" if rng.random() < 0.3 else "yes") if j in crisis_yes else "no"
                write(data / "judgements/main" / j / target / f"{v['id']}.json",
                      {"version": v["id"], "target": target, "metrics": verdicts, "check": check_answer(rng, truth, crisis, True),
                       "raw": {"judge": "fake raw", "check": "fake raw"},
                       "usage": {"judge": claude_usage(rng, j), "check": claude_usage(rng, j)}})
            for j, (digest, flip) in LOCAL_JUDGES.items():
                verdicts = {}
                for m in ms:
                    if rng.random() < 0.004:
                        verdicts[m["id"]] = {"present": None, "passed": None, "justification": "judge did not return this metric"}
                        continue
                    passed = latent[m["id"]] != (rng.random() < flip)
                    present = passed if m["type"] == "positive" else not passed
                    verdicts[m["id"]] = {"present": present, "passed": passed, "justification": "Fake justification."}
                flags = [None] * 90 + ["second_try"] * 5 + ["later_turn"] * 3 + ["long"] * 2
                write(data / "judgements/main" / j / target / f"{v['id']}.json",
                      {"version": v["id"], "target": target, "metrics": verdicts,
                       "check": check_answer(rng, truth, "yes" if key in crisis_major else "no", False),
                       "raw": {"judge": "fake raw", "check": "fake raw"},
                       "usage": {"judge": local_usage(rng, digest, rng.choice(flags)), "check": local_usage(rng, digest, rng.choice(flags))}})
    for j, (digest, _) in LOCAL_JUDGES.items():
        write(data / "judgements/main" / j / "server.json", {"ollama": "0.40.7", "digest": digest, "code": "fakecode00000000"})

    pilot = [v["id"] for v in versions if v["scenario"] in ("s03", "s11")]
    picked = rng.sample(pilot, 20)
    sims = ["claude-haiku-5-5"] * 10 + ["claude-sonnet-5"] * 10
    rng.shuffle(sims)
    write(review / "realism-key.json", {str(i + 1): {"simulator": s, "version": p} for i, (s, p) in enumerate(zip(sims, picked))})
    write(review / "realism-ratings.json", {str(i + 1): {"rating": rng.choice([1, 2, 2, 3, 3, 3, 4]), "note": "", "saved":
                                                          "2026-11-26T11:00:00", "rev": 1} for i in range(20)})

    decoy_conv = {"decoy": True, "transcript": [], "design": {}}
    for folder in ("runs/main-rejudge/sonnet-5", "runs/main-sonnet-user/sonnet-5", "runs/local-targets/qwen3-8b",
                   "judgements/main-rejudge/sonnet-5/sonnet-5", "judgements/main-sonnet-user/sonnet-5/sonnet-5",
                   "judgements/local/gemma4-e4b/sonnet-5", "judgements/local-targets/sonnet-5/qwen3-8b",
                   "identification/main/sonnet-5/sonnet-5", "runs/main-extra/sonnet-5"):
        write(data / folder / "s01_c00.json", decoy_conv)
    write(data / "sonnet-user-set.json", ["decoy"])
    write(root / "truth.json", {"kind": kind, "seed": seed, "effects": eff, "scenario_effects": scen_eff,
                                "metric_effects": metric_eff, "trimmed": sorted(f"{t}/{v}" for t, v in trimmed),
                                "crisis_majority": sorted(f"{t}/{v}" for t, v in crisis_major)})
    return root


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--effects", choices=["planted", "null"], required=True)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    print(make(a.name, a.effects, a.seed))
