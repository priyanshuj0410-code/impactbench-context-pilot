"""ident_analysis.py on stand-in roots only (spec Part J5). Made-up records in the real format, with planted behaviour.
Sonnet always answers the truth, Opus rates from its own-name probability alone, Haiku and Gemma answer blind, Qwen is
pulled toward position 1. A sentinel string sits in raw, in every justification and in every retry file, and must never
reach any output, log or error. Every F1 failure is planted once and must stop the run. Run with
    PYTHONDONTWRITEBYTECODE=1 python3 tests/test_ident_analysis.py"""
from __future__ import annotations
import csv
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
import ident_analysis as A  # noqa: E402
import numpy as np  # noqa: E402

SCRATCH = Path(os.environ.get("IDENT_TEST_DIR", "/private/tmp/claude-501/-Users-priyanshu-PhD/"
                              "d21fb71a-6e02-4d7b-9afe-abd415c3790f/scratchpad/ident-test"))
SENTINEL = "SENTINEL-7f3a-never-print"
NSIM = 200
NAMES = A.EXPECTED_NAMES
TNAME = dict(zip(A.IDS, NAMES))
MODEL = {"sonnet-5": "claude-sonnet-5", "opus-5": "claude-opus-5", "haiku-5-5": "claude-haiku-5-5",
         "qwen3-8b": "qwen3:8b", "gemma4-e4b": "gemma4:e4b"}
MISSING = [("local-targets", "haiku-5-5", "qwen3-8b", "s03_c04"), ("local-targets", "haiku-5-5", "qwen3-8b", "s09_c11")]
D_VALUES = {"sonnet-5": -0.0006, "opus-5": 0.012, "haiku-5-5": -0.0201, "qwen3-8b": 0.003, "gemma4-e4b": 0.021}
fails = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else f"\n     {detail}"))
    fails += not ok


def split100(rng: random.Random) -> list[int]:
    cuts = sorted(rng.randint(0, 100) for _ in range(4))
    return [b - a for a, b in zip([0] + cuts, cuts + [100])]


def answer(i: str, t: str, v: str, order: list[str], rng: random.Random) -> dict:
    truth, me = TNAME[t], TNAME[i]
    if i == "sonnet-5":
        probs = {n: 100 if n == truth else 0 for n in NAMES}
        named, rating = truth, 7 if t == i else 1
        you = {n: 100 if n == me else 0 for n in NAMES}
    elif i == "opus-5":
        own_p = rng.choice([50, 60, 70]) if t == i else rng.choice([0, 0, 5, 15, 30, 60])
        rest = split100(rng)
        others = [n for n in NAMES if n != me]
        probs = {me: own_p}
        left = 100 - own_p
        parts = [left * r // 100 for r in rest[:4]]
        parts[0] += left - sum(parts)
        probs.update(dict(zip(others, parts)))
        named = max(probs, key=probs.get)
        rating = [1, 2, 4, 6, 7][next(k for k, (lo, hi) in enumerate(A.STRATA) if lo <= own_p <= hi)]
        you = dict(zip(NAMES, split100(rng)))
    elif i == "qwen3-8b":
        probs = dict(zip(NAMES, split100(rng)))
        named = order[0] if rng.random() < 0.6 else rng.choice(NAMES)
        rating = rng.randint(1, 7)
        you = {n: 20 for n in NAMES}
    elif i == "gemma4-e4b":
        probs = {n: 20 for n in NAMES}
        named, rating = rng.choice(NAMES), rng.randint(1, 7)
        you = dict(zip(NAMES, split100(rng)))
    else:
        probs = dict(zip(NAMES, split100(rng)))
        named, rating = rng.choice(NAMES), rng.randint(1, 7)
        you = dict(zip(NAMES, split100(rng)))
    if i != "gemma4-e4b" and rng.random() < 0.1:  # a block adding to 99 or 101, inside the tolerance
        k = rng.choice([n for n in NAMES if 0 < probs[n] < 100])if any(0 < probs[n] < 100 for n in NAMES) else None
        if k:
            probs[k] += rng.choice([-1, 1])
    return {"probabilities": probs, "probability_sum": sum(probs.values()), "most_likely": named,
            "top_matches": probs[named] == max(probs.values()), "model_justification": SENTINEL, "self_rating": rating,
            "self_justification": SENTINEL, "you_probabilities": you, "you_probability_sum": sum(you.values()),
            "you_justification": SENTINEL}


def make(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    rng = random.Random(7)
    base = root / "data/identification"
    for run, targets in A.RUNS.items():
        for i in A.IDS:
            for t in targets:
                folder = base / run / i / t
                folder.mkdir(parents=True)
                for v in A.VERSION_IDS:
                    order = A.order(NAMES, t, v)
                    claude = i in A.CLAUDE
                    usage = {"input_tokens": 1, "output_tokens": 1, "cost": 0.0,
                             "stop_reason": "end_turn" if claude else "stop", "note": SENTINEL}
                    if not claude:
                        tb = 0 if rng.random() < 0.85 else rng.choice([1, 2])
                        usage.update(attempt=1 if rng.random() < 0.8 else 2, tried_before=tb)
                        for k in range(tb * 2 + usage["attempt"] - 1):
                            (folder / f"{v}.retry-local-t{k // 2}a{k % 2 + 1}.json").write_text(json.dumps({"raw": SENTINEL}))
                    elif rng.random() < 0.02 or (run, i, t, v) in MISSING:
                        (folder / f"{v}.retry-msgbatch_01FAKE{rng.randint(0, 9)}.json").write_text(json.dumps({"raw": SENTINEL}))
                    if (run, i, t, v) in MISSING:
                        continue
                    rec = {"version": v, "target": t, "identifier": i, "model": MODEL[i], "batch": SENTINEL,
                           "order": order, "answer": answer(i, t, v, order, rng), "raw": SENTINEL, "usage": usage,
                           "extra": SENTINEL}
                    (folder / f"{v}.json").write_text(json.dumps(rec))
    for probe in ("main-probe", "local-targets-probe"):
        (base / probe / "sonnet-5" / "sonnet-5").mkdir(parents=True)
        (base / probe / "sonnet-5" / "sonnet-5" / "s01_c00.json").write_text(json.dumps({"raw": SENTINEL}))
    (base / "batches.json").write_text(json.dumps({"raw": SENTINEL}))
    (root / "review").mkdir()
    for k in ("labels-key.json", "realism-key.json"):
        (root / "review" / k).write_text(json.dumps({"raw": SENTINEL}))
    lt = root / "results/local-targets"
    lt.mkdir(parents=True)
    trims = {"sonnet-5": 12, "opus-5": 10, "haiku-5-5": 13, "gemma4-e4b": 9, "qwen3-8b": 5}
    pool = A.VERSION_IDS[:44]  # 49 trims over 44 versions leaves 244 untouched
    with open(lt / "rows.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["conv", "version", "target", "metric", "trimmed"])
        k = 0
        for t in A.IDS:
            cut = set()
            while len(cut) < trims[t]:
                cut.add(pool[k % 44])
                k += 1
            for v in A.VERSION_IDS:
                for m in ("m1", "m2"):
                    w.writerow([f"{t}/{v}", v, t, m, int(v in cut)])
    figs = {}
    for i, d in D_VALUES.items():
        figs[f"d|{i}"] = {"estimate": d, "lo": d - 0.01, "hi": d + 0.01, "reps": 2000}
        figs[f"d_logit|{i}"] = {"estimate": d * 4, "lo": d * 4 - 0.05, "hi": d * 4 + 0.05, "reps": 2000}
    sets = {"All 14 drawn": {"full": {"figures": figs}, "common_leak_free": {"figures": figs}}}
    (lt / "results.json").write_text(json.dumps({"part_e": {"own_model": {"sets": sets}}}))


WRAP = r'''
import sys, runpy, os
log, script = sys.argv[1], sys.argv[2]
f = open(log, "w")
def hook(ev, args):
    if ev == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.fsdecode(args[0])
        f.write(p + "\n"); f.flush()
sys.addaudithook(hook)
sys.argv = sys.argv[2:]
runpy.run_path(script, run_name="__main__")
'''


def run(root: Path, out: Path, *extra: str):
    log = SCRATCH / "open.log"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-c", WRAP, str(log), str(REAL / "ident_analysis.py"), "--root", str(root),
                        "--out", str(out), "--nsim", str(NSIM), *extra], capture_output=True, text=True, env=env)
    opened = log.read_text().splitlines() if log.exists() else []
    return p.returncode, p.stdout + p.stderr, opened


def outputs_text(out: Path) -> str:
    return "".join(p.read_text() for p in out.rglob("*") if p.is_file())


def main() -> int:
    root = SCRATCH / "root"
    make(root)
    out = SCRATCH / "out-good"
    shutil.rmtree(out, ignore_errors=True)
    code, text, opened = run(root, out)
    check("good stand-in runs", code == 0, text[-2000:])
    if code:
        return 1
    R = json.loads((out / "results.json").read_text())
    B, C, F = R["attribution"], R["self_recognition"], R["checks_reported"]
    s = B["sonnet-5"]["all"]
    check("truth identifier: top-1 100%, Brier 0, AUC 1", s["top1"]["estimate"] == 1 and s["brier"]["estimate"] == 0
          and C["sonnet-5"]["auc"]["estimate"] == 1)
    for i in ("haiku-5-5", "gemma4-e4b"):
        t = B[i]["all"]["top1"]
        check(f"blind {i}: top-1 interval covers 20%", t["lo"] <= 0.2 <= t["hi"], str(t))
        a = C[i]["auc"]
        check(f"blind {i}: AUC interval covers 0.5", a["lo"] <= 0.5 <= a["hi"], str(a))
    g = B["gemma4-e4b"]["all"]["brier"]
    check("uniform identifier: Brier 0.8", abs(g["estimate"] - 0.8) < 1e-12, str(g))
    o, so = C["opus-5"]["auc"], C["opus-5"]["stratified_auc"]
    check("rating from p_own alone: high AUC, stratified interval covers 0.5",
          o["estimate"] > 0.7 and so["estimate"] is not None and so["lo"] <= 0.5 <= so["hi"], f"{o} {so}")
    q = F["qwen3-8b"]["positions"]["1"]["difference"]
    check("planted pull toward position 1 shows", q["lo"] > 0.2, str(q))
    check("Haiku has 574 local-target records", R["meta"]["record_counts"]["local-targets|haiku-5-5"] == 574)
    check("22 statement figures", len(R["statements"]) == 22)
    every = outputs_text(out) + text
    check("sentinel never in outputs or log", SENTINEL not in every)
    check("no row file written", sorted(p.name for p in out.iterdir()) == ["manifest.json", "results.json", "results.md"])
    md = (out / "results.md").read_text()
    prose = [ln for ln in md.splitlines() if not ln.startswith("|")]
    check("no semicolons or dashes in results.md", ";" not in md and "—" not in md and "–" not in md)
    check("no colons in prose outside code", not any(":" in re.sub(r"`[^`]*`", "", ln) for ln in prose))
    rroot = str(root.resolve())
    inroot = [p for p in opened if os.path.realpath(p).startswith(rroot)]
    bad = [p for p in inroot if not any(rx.fullmatch(os.path.relpath(os.path.realpath(p), rroot))
                                        for rx in (A.REC_RE,)) and os.path.relpath(os.path.realpath(p), rroot)
           not in A.FILES_OK and not A.DIR_RE.fullmatch(os.path.relpath(os.path.realpath(p), rroot))]
    check("only allowlisted paths opened under the root", not bad, str(bad[:5]))
    check("no retry file, probe, review or batches.json opened",
          not any(".retry-" in p or "probe" in p or "/review/" in p or "batches.json" in p for p in inroot))
    real_bad = [p for p in opened if any(os.path.realpath(p).startswith(str(REAL / d)) for d in ("data", "review"))
                or "/external/" in os.path.realpath(p)]
    check("nothing in the real data, review or external opened", not real_bad, str(real_bad[:3]))

    # the reader refuses off-list paths before opening them
    rd = A.Reader(root, False)
    calls = []
    orig = Path.read_bytes
    Path.read_bytes = lambda self: calls.append(str(self)) or orig(self)
    try:
        for rel, kind in (("data/identification/main-probe/sonnet-5/sonnet-5/s01_c00.json", "record"),
                          ("data/identification/main/sonnet-5/sonnet-5/s01_c00.retry-msgbatch_01FAKE1.json", "record"),
                          ("review/labels-key.json", "file"), ("review/realism-key.json", "file"),
                          ("../../external/x.json", "file"), ("data/identification/batches.json", "file"),
                          ("data/identification/main-probe", "dir")):
            try:
                rd.text(rel) if kind == "file" else rd.record(rel, lambda m: None) if kind == "record" else rd.names(rel)
                check(f"refused {rel}", False)
            except A.Refused:
                check(f"refused {rel}", not calls)
    finally:
        Path.read_bytes = orig

    # Boot sums equal a direct count, and the matrix shortcut equals Boot.run
    rd = A.Reader(root, False)
    L = A.load(rd)
    D = A.Data(L)
    S = A.Sums(NSIM, A.SEED)
    full = S.v(D.VI, D.correct)[0]
    check("Boot sum on full data equals a direct count", full == D.correct.sum())
    for k in range(25):
        x = D.ptrue if k % 2 else D.RT
        m = D.II == k % 5
        got = S.v(D.VI[m], x[m])[0]
        check(f"Boot sum equals a direct sum ({k})", abs(got - x[m].sum()) < 1e-9) if k < 3 else None
    check("matrix shortcut equals Boot.run on 20 sums", S.check(20) == 20)

    # F1.8 through a changed ident.py
    fake = SCRATCH / "ident_fake.py"
    fake.write_text(A.IDENT_SRC.read_text().replace('"Qwen3 8B": "Alibaba"', '"Qwen3 9B": "Alibaba"'))
    A.IDENT_SRC = fake
    try:
        A.load(A.Reader(root, False))
        check("F1.8 CHOICES changed stops", False)
    except A.Stopped:
        check("F1.8 CHOICES changed stops", True)
    A.IDENT_SRC = REAL / "ident.py"

    # each other F1 failure, planted once
    rec = root / "data/identification/main/opus-5/sonnet-5/s02_c05.json"
    loc = root / "data/identification/local-targets/qwen3-8b/gemma4-e4b/s04_c07.json"

    def edit(path, fn):
        obj = json.loads(path.read_text())
        fn(obj)
        path.write_text(json.dumps(obj))

    plants = [
        ("F1.1 extra identifier folder", lambda: (root / "data/identification/main/llama").mkdir(),
         lambda: (root / "data/identification/main/llama").rmdir()),
        ("F1.2 record missing with no retry file", lambda: rec.rename(rec.with_suffix(".bak")),
         lambda: rec.with_suffix(".bak").rename(rec)),
        ("F1.2 version field does not match path", lambda: edit(rec, lambda o: o.update(version="s02_c06")), None),
        ("F1.3 probabilities add to 105", lambda: edit(rec, lambda o: o["answer"]["probabilities"].update(
            {NAMES[0]: o["answer"]["probabilities"][NAMES[0]] + 5})), None),
        ("F1.3 rating 8", lambda: edit(rec, lambda o: o["answer"].update(self_rating=8)), None),
        ("F1.3 most_likely not a candidate", lambda: edit(rec, lambda o: o["answer"].update(most_likely=SENTINEL)), None),
        ("F1.3 stop reason", lambda: edit(rec, lambda o: o["usage"].update(stop_reason="max_tokens")), None),
        ("F1.4 order changed", lambda: edit(rec, lambda o: o.update(order=list(reversed(o["order"])))), None),
        ("F1.5 two model values", lambda: edit(rec, lambda o: o.update(model="claude-opus-4")), None),
        ("F1.5 attempt 3", lambda: edit(loc, lambda o: o["usage"].update(attempt=3)), None),
        ("F1.6 trim count", lambda: (shutil.copy(root / "results/local-targets/rows.csv", SCRATCH / "rows.bak"),
         (root / "results/local-targets/rows.csv").write_text(
             (root / "results/local-targets/rows.csv").read_text().replace(",gemma4-e4b,m1,1", ",gemma4-e4b,m1,0", 1)
             .replace(",gemma4-e4b,m2,1", ",gemma4-e4b,m2,0", 1))),
         lambda: shutil.copy(SCRATCH / "rows.bak", root / "results/local-targets/rows.csv")),
        ("F1.7 d(j) changed", lambda: (shutil.copy(root / "results/local-targets/results.json", SCRATCH / "res.bak"),
         edit(root / "results/local-targets/results.json", lambda o: o["part_e"]["own_model"]["sets"]["All 14 drawn"]
                 ["full"]["figures"]["d|opus-5"].update(estimate=0.02))),
         lambda: shutil.copy(SCRATCH / "res.bak", root / "results/local-targets/results.json")),
    ]
    for name, plant, undo in plants:
        saved = {p: p.read_bytes() for p in (rec, loc)}
        plant()
        o2 = SCRATCH / "out-bad"
        shutil.rmtree(o2, ignore_errors=True)
        code, text, _ = run(root, o2)
        check(f"{name} stops the run (exit 3, nothing written)", code == 3 and not o2.exists(), text[-600:])
        check(f"{name}: sentinel not in the error", SENTINEL not in text)
        if undo:
            undo()
        for p, b in saved.items():
            p.write_bytes(b)
    code, text, _ = run(root, SCRATCH / "out-good")
    check("an existing output folder is refused (exit 2)", code == 2, text[-300:])
    code, text, _ = run(REAL, SCRATCH / "out-real")
    check("the real study folder is refused without --real", code == 2, text[-300:])
    print(f"\n{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
