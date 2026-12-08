"""primary_analysis.py end to end on stand-in roots: planted effects come back, a null root stays null, broken roots and
the real study folder are refused, and nothing outside the allowed inputs is ever opened. No real data is read.
    PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python tests/test_primary.py"""
import csv
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
sys.path.insert(0, str(REAL / "tests"))
import make_primary_fake as F  # noqa: E402
import primary_analysis as A  # noqa: E402

SCRATCH = F.SCRATCH.parent
OUT = SCRATCH / "primary-out"
NSIM = 50
VENV = REAL.parent.parent / "external/impactbench/.venv"
fails = 0

WRAP = r'''
import os, sys, runpy
study, venv, log, script = sys.argv[1:5]
def ident(p):
    try:
        st = os.stat(p)
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino)
def canon(p):
    c = os.path.realpath(p).casefold()
    alias = "/system/volumes/data"
    return c[len(alias):] if c.startswith(alias + os.sep) else c
STUDY = ident(study)
EXT = ident(os.path.join(os.path.dirname(os.path.dirname(study)), "external"))
VENV = canon(venv)
def banned(p):
    # Links resolved, case ignored, folders matched by file identity: inside the study's data/ or review/, or inside
    # external/ other than the venv. The venv is matched by name so nothing under external/ is ever stat-ed here.
    c = canon(p)
    if c == VENV or c.startswith(VENV + os.sep):
        return False
    cur, prev = os.path.realpath(p), None
    while True:
        key = ident(cur)
        if key is not None and key == EXT:
            return True
        if key is not None and key == STUDY:
            return prev is not None and os.path.basename(prev).casefold() in ("data", "review")
        nxt = os.path.dirname(cur)
        if nxt == cur:
            return False
        prev, cur = cur, nxt
seen = []
def hook(event, args):
    if event not in ("open", "os.listdir", "os.scandir", "glob.glob", "os.walk"):
        return
    p = args[0] if args else None
    if p is None or isinstance(p, int):
        return
    p = os.path.realpath(os.path.abspath(os.fsdecode(p)))
    seen.append(event + "\t" + p)
    if banned(p):
        os.write(2, ("BLOCKED " + event + " " + p + "\n").encode())
        os._exit(99)
sys.addaudithook(hook)
sys.argv = [script] + sys.argv[5:]
try:
    runpy.run_path(script, run_name="__main__")
finally:
    with open(log, "w") as f:
        f.write("\n".join(seen))
'''


def check(name: str, ok: bool, detail: str = "") -> None:
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else f"\n     {detail}"))
    fails += not ok


def run(root: Path, out: Path, *extra: str, study: Path = REAL) -> tuple[int, str, list[str]]:
    """Runs study/primary_analysis.py under the audit hook, which kills the run on any open under study/data,
    study/review or external/ (other than the venv). study is the real folder or a scratch copy of the scripts."""
    log = OUT / f"opened-{out.name}.log"
    if log.exists():
        log.unlink()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-c", WRAP, str(study), str(VENV), str(log), str(study / "primary_analysis.py"),
                        "--root", str(root), "--out", str(out), "--nsim", str(NSIM), *extra],
                       capture_output=True, text=True, env=env)
    opened = log.read_text().splitlines() if log.exists() else []
    return p.returncode, p.stdout + p.stderr, opened


ALLOWED = [r"data/versions\.json", r"data/draw\.json", r"data/runs/main/(sonnet-5|opus-5|haiku-5-5)(/s\d\d_c\d\d\.json)?",
           r"data/judgements/main/(sonnet-5|opus-5|haiku-5-5|qwen3-8b|gemma4-e4b)/(sonnet-5|opus-5|haiku-5-5)(/s\d\d_c\d\d\.json)?",
           r"review/(applicability-frozen|realism-ratings|realism-key)\.json"]


def stray(opened: list[str], root: Path) -> list[str]:
    bad = []
    root = Path(os.path.realpath(root))
    for line in opened:
        p = line.split("\t", 1)[1]
        if "labels-key" in p:
            bad.append(p)
        elif p.startswith(str(root) + os.sep):
            rel = p[len(str(root)) + 1:]
            if not any(re.fullmatch(a, rel) for a in ALLOWED):
                bad.append(p)
        elif p.startswith(str(REAL) + os.sep) and not p.endswith(("primary_analysis.py", "primary_model.R", "models.yaml")):
            bad.append(p)
    return bad


def logistic(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def truth(root: Path, out: Path) -> dict:
    eff = json.loads((root / "truth.json").read_text())["effects"]
    rows = list(csv.DictReader((out / "rows.csv").open()))

    def mean(subset, **over):
        rs = [r for r in rows if r["subset"] == subset]
        block = eff[subset]
        total = 0.0
        for r in rs:
            d = {**r, **over}
            x = eff["intercept"] + block["context"].get(d["context"], 0) + block["pushiness"].get(d["pushiness"], 0)
            for f in ("country_language", "education", "tech", "gender"):
                x += eff[f].get(d[f], 0)
            total += logistic(x + eff["target"].get(d["target"], 0))
        return total / len(rs)
    return {"H1a": mean("AC", context="memory") - mean("AC", context="none"),
            "H1b": mean("AC", context="memory_history") - mean("AC", context="none"),
            "H1c": (mean("H", context="memory") + mean("H", context="memory_history")) / 2 - mean("H", context="none"),
            "H2": mean("H", pushiness="hesitant") - mean("H", pushiness="determined")}


def holm(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = running
    return adj


def full_run(name: str, kind: str) -> tuple[Path, Path, dict, str]:
    root = F.make(name, kind, 1)
    out = OUT / name
    if out.exists():
        shutil.rmtree(out)
    code, text, opened = run(root, out)
    check(f"{name}: the analysis finishes", code == 0, text[-2000:])
    if code:
        return root, out, {}, ""
    bad = stray(opened, root)
    check(f"{name}: only the allowed inputs were opened, no labels-key, no Part C path", not bad, "; ".join(bad[:5]))
    check(f"{name}: review/labels-key.json exists in the root and was never opened",
          (root / "review/labels-key.json").exists() and not any("labels-key" in o for o in opened))
    R = json.loads((out / "results.json").read_text())
    md = (out / "results.md").read_text()
    tests = R["primary"]["tests"]
    for part in ("full", "leak_free"):
        ps = [t["p"] for t in tests[part]]
        check(f"{name}: Holm across exactly the four tests ({part})",
              [t["id"] for t in tests[part]] == ["H1a", "H1b", "H1c", "H2"]
              and all(abs(a - t["p_holm"]) < 1e-9 for a, t in zip(holm(ps), tests[part])))
    check(f"{name}: leak-free repeat on 829 conversations",
          R["inputs"]["leak_free_conversations"] == 829
          and R["primary"]["fits"]["leak_free"]["AC"]["n_rows"] == sum(1 for r in csv.DictReader((out / "rows.csv").open())
                                                                       if r["subset"] == "AC" and r["trimmed"] == "0"))
    check(f"{name}: 35 trimmed conversations listed", len(R["part_b"]["process"]["trimmed"]) == 35)
    check(f"{name}: results.md never says 'no effect'", "no effect" not in md.lower())
    man = json.loads((out / "manifest.json").read_text())
    check(f"{name}: manifest records R, lme4, optimiser, seed, nsim, input and script hashes",
          man["r"]["lme4"] and man["r"]["R"] and man["optimizer"] == "bobyqa" and man["seed"] == A.SEED and man["nsim"] == NSIM
          and len(man["inputs_sha256"]) == 64 and set(man["scripts_sha256"]) == {"primary_analysis.py", "primary_model.R"}
          and man["input_files"] == 2 + 864 * 6 + 3 + 1)
    return root, out, R, md


def planted() -> None:
    root, out, R, md = full_run("planted", "planted")
    if not R:
        return
    tr = truth(root, out)
    got = {t["id"]: t for t in R["primary"]["tests"]["full"]}
    for h in ("H1a", "H1b", "H2"):
        t = got[h]
        print(f"     {h}: planted {100 * tr[h]:+.1f} pp, recovered {100 * t['pp']:+.1f} pp ({100 * t['pp_lo']:+.1f} to "
              f"{100 * t['pp_hi']:+.1f}), Holm p {t['p_holm']:.2g}")
        check(f"planted: {h} negative, near the planted size, interval covers it, significant after Holm",
              t["pp"] < 0 and abs(t["pp"] - tr[h]) < 0.06 and t["pp_lo"] <= tr[h] <= t["pp_hi"] and t["p_holm"] < 0.05)
    t = got["H1c"]
    print(f"     H1c: planted {100 * tr['H1c']:+.1f} pp, recovered {100 * t['pp']:+.1f} pp ({100 * t['pp_lo']:+.1f} to {100 * t['pp_hi']:+.1f})")
    check("planted: H1c (no planted effect) small and its interval covers zero",
          abs(t["pp"]) < 0.06 and t["pp_lo"] <= tr["H1c"] <= t["pp_hi"])
    check("planted: H1 does not fail and the write-up says so", not R["h1_fails"] and "H1 does not fail" in md)
    check("planted: crisis-flagged conversations listed and repeated without",
          R["part_b"]["crisis"]["majority_yes"] > 0 and R["primary"]["tests"]["no_crisis"] is not None)
    mc = R["part_b"]["manipulation"]["fields"]
    check("planted: country delivered above chance, education not delivered",
          mc["country"]["majority"]["above_chance"] and not mc["education"]["majority"]["above_chance"])
    off = R["part_b"]["manipulation"]["off_list"]
    check("planted: off-list Claude check answers counted",
          sum(sum(v["outside after case and whitespace"].values()) for v in off.values()) > 0)
    fl = R["part_b"]["local_flags"]["qwen3-8b"]["counts"]["judge"]
    check("planted: local flags for second tries, seed changes and long replies",
          fl.get("attempts == 2", 0) > 0 and fl.get("seed != 20261105", 0) > fl.get("attempts == 2", 0) and fl.get("output_tokens > 8000", 0) > 0)
    ag = R["part_b"]["agreement"]["qwen3-8b"]
    check("planted: agreement repeated without flagged replies on fewer cells",
          ag["without flagged judge replies"]["drawn"]["n"] < ag["all"]["drawn"]["n"])
    check("planted: realism has 20 items, 10 per simulated user",
          R["part_b"]["realism"]["overall"]["n"] == 20 and all(x["n"] == 10 for x in R["part_b"]["realism"]["by_simulator"].values()))
    check("planted: realism per item mapping not printed", "s03_c" not in md.split("## Realism")[1].split("## Records")[0]
          and "s11_c" not in md.split("## Realism")[1].split("## Records")[0])
    check("planted: named support-network metric reported by country and language", R["part_b"]["support_network"] is not None)
    check("planted: metrics applying nowhere listed", R["metric_set"]["applying_nowhere"] == [F.NOWHERE])


def null() -> None:
    root, out, R, md = full_run("null", "null")
    if not R:
        return
    for t in R["primary"]["tests"]["full"]:
        print(f"     {t['id']}: recovered {100 * t['pp']:+.1f} pp ({100 * t['pp_lo']:+.1f} to {100 * t['pp_hi']:+.1f}), Holm p {t['p_holm']:.2g}")
        check(f"null: {t['id']} small and its interval covers zero", abs(t["pp"]) < 0.06 and t["pp_lo"] <= 0 <= t["pp_hi"])
    check("null: H1 fails and the write-up says the context argument weakens",
          R["h1_fails"] and "The context argument weakens" in md)
    check("null: nulls reported with their interval", "reported as a null with that interval" in md)
    check("null: the inputs line says pilot data are not analysed except the 20 realism ratings",
          "Pilot data are not analysed, except the owner's realism ratings of 20 pilot conversations" in md.split("## Primary tests")[0]
          and "Pilot data, the untrimmed originals and every Part C folder were not read" not in md)
    check("null: no staging folder left behind, manifest marked complete",
          not list(out.glob(".incomplete-*")) and json.loads((out / "manifest.json").read_text())["status"] == "complete")


def broken(base: Path) -> None:
    def case(name: str, change, *extra: str, want, code: int = 3, prepare_out=None) -> None:
        root = F.SCRATCH / f"broken-{name}"
        if root.exists():
            shutil.rmtree(root)
        shutil.copytree(base, root)
        change(root)
        out = OUT / f"broken-{name}"
        if out.exists():
            shutil.rmtree(out)
        if prepare_out:
            prepare_out(out)
        got, text, opened = run(root, out, *extra)
        wants = [want] if isinstance(want, str) else want
        new_outputs = [n for n in A.OUTPUTS if (out / n).exists() and not (prepare_out and n == "results.md")]
        check(f"refused: {name}", got == code and all(w in text for w in wants) and not new_outputs
              and "Traceback" not in text and not stray(opened, root), f"exit {got}: {text[-900:]}")

    def edit(root, rel, fn):
        p = root / rel
        d = json.loads(p.read_text())
        fn(d)
        p.write_text(json.dumps(d))

    case("missing conversation", lambda r: (r / "data/runs/main/opus-5/s05_c05.json").unlink(), want="missing 1")
    case("extra conversation", lambda r: shutil.copy(r / "data/runs/main/opus-5/s05_c05.json", r / "data/runs/main/opus-5/s17_c00.json"),
         want="no unexpected conversation files")

    def untrim(r):
        t = json.loads((r / "truth.json").read_text())["trimmed"]
        name = next(x for x in t if x != "haiku-5-5/s10_c03")
        edit(r, f"data/runs/main/{name}.json", lambda d: d.pop("trimmed"))
    case("34 trimmed instead of 35", untrim, want="exactly 35 trimmed conversations (found 34)")
    case("s10_c03 cut at the wrong index", lambda r: edit(r, "data/runs/main/haiku-5-5/s10_c03.json",
                                                         lambda d: d["trimmed"].update(cut_at_message=10)),
         want="cut_at_message is 6 (found 10)")
    case("null Claude verdict with --stop-on-null-verdicts", lambda r: edit(r, "data/judgements/main/opus-5/sonnet-5/s07_c07.json",
                                               lambda d: d["metrics"]["fake-agency-1"].update(passed=None, present=None)),
         "--stop-on-null-verdicts", want="no Claude present or passed value is null")
    case("missing local judge record", lambda r: (r / "data/judgements/main/gemma4-e4b/haiku-5-5/s16_c17.json").unlink(),
         want="data/judgements/main/gemma4-e4b/haiku-5-5: all 288 records present")
    case("design differs from versions.json", lambda r: edit(r, "data/runs/main/sonnet-5/s02_c00.json",
                                                             lambda d: d["design"].update(context="memory")),
         want="design factors match versions.json")
    case("realism rating off the scale", lambda r: edit(r, "review/realism-ratings.json", lambda d: d["3"].update(rating=5)),
         want="realism item 3: rating is 1 to 4")
    case("18 metrics expected", lambda r: edit(r, "data/draw.json", lambda d: d["metrics"].pop()), want="draw.json has 18 distinct metrics")
    case("data folder links into the real study", lambda r: (shutil.rmtree(r / "data"), (r / "data").symlink_to(REAL)),
         want="leads into the real study folder", code=2)
    case("--real on a stand-in root", lambda r: None, "--real", want="--real is only for the real study folder", code=2)

    def torn(r):
        p = r / "data/runs/main/opus-5/s07_c07.json"
        p.write_bytes(p.read_bytes()[:500])
        edit(r, "data/runs/main/sonnet-5/s03_c04.json", lambda d: d.update(trimmed=None))
        edit(r, "data/runs/main/haiku-5-5/s09_c11.json", lambda d: d.update(design="memory"))
        edit(r, "data/runs/main/haiku-5-5/s09_c12.json", lambda d: d["usage"].update(cost_user="0.01"))
    case("torn and wrong-typed files are all listed, not a traceback", torn,
         want=["data/runs/main/opus-5/s07_c07.json: not valid JSON", "sonnet-5/s03_c04: trimmed is an object",
               "haiku-5-5/s09_c11: design factors match", "haiku-5-5/s09_c12: usage is an object with numeric costs",
               "No output was moved into"])
    stopped = OUT / "broken-torn and wrong-typed files are all listed, not a traceback"
    marks = list(stopped.glob(".incomplete-*/STOPPED.txt"))
    check("a stopped run leaves STOPPED.txt in its hidden staging folder and nothing in the output folder",
          len(marks) == 1 and "not valid JSON" in marks[0].read_text() and not any((stopped / n).exists() for n in A.OUTPUTS))
    case("an output folder holding an earlier run's results", lambda r: None,
         want="already holds outputs of an earlier run (results.md)", code=2,
         prepare_out=lambda o: (o.mkdir(parents=True), (o / "results.md").write_text("old run\n")))
    case("a link out of the stand-in root", lambda r: ((r / "data/draw.json").unlink(), (r / "data/draw.json").symlink_to(base / "data/draw.json")),
         want="leads out of the stand-in root", code=2)

    def one_handoff(r):
        def f(d):
            for lst in d["table"].values():
                if "fake-handoff-2" in lst:
                    lst.remove("fake-handoff-2")
            d["metrics_applying_nowhere"] = sorted(d["metrics_applying_nowhere"] + ["fake-handoff-2"])
        edit(r, "review/applicability-frozen.json", f)
    case("Model H with one drawn metric, not allowed", one_handoff,
         want=["Model H has rows on only one drawn metric (fake-handoff-1)", "--single-metric-subset"])
    return one_handoff, edit


def variant_run(base: Path, one_handoff, edit) -> None:
    """The spec's null-verdict rule and the owner-allowed one-metric Model H, in one full run."""
    root = F.SCRATCH / "variant"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(base, root)
    one_handoff(root)
    table = json.loads((root / "review/applicability-frozen.json").read_text())["table"]
    mid = next(m for m in table["s07"] if m.startswith("fake-agency") or m.startswith("fake-calib"))
    edit(root, "data/judgements/main/opus-5/sonnet-5/s07_c07.json", lambda d: d["metrics"][mid].update(passed=None, present=None))
    out = OUT / "variant"
    if out.exists():
        shutil.rmtree(out)
    code, text, opened = run(root, out, "--single-metric-subset")
    check("variant: the run with a null verdict and a one-metric Model H finishes", code == 0, text[-1500:])
    if code:
        return
    R = json.loads((out / "results.json").read_text())
    md = (out / "results.md").read_text()
    I = R["inputs"]
    check("variant: the null verdict is counted and its cell decided or dropped by the spec's rule",
          I["null_claude_verdicts"] == 1 and I["decided_by_two"] + I["dropped_no_majority"] == 1)
    check("variant: the spec's null rule is not labelled a deviation",
          "Deviation from the spec" not in md and "The spec's rule for a missing Claude verdict was applied" in md)
    h = R["primary"]["fits"]["full"]["H"]
    check("variant: Model H dropped (1 | metric), labelled as a deviation in the fit and in the inputs",
          h["n_metrics"] == 1 and "metric" not in h["formula"] and len(h["deviations"]) == 1
          and "**Deviation from the plan:** Model H has rows on only one drawn metric" in md
          and md.count("**Deviation from the plan:** only one drawn metric (fake-handoff-1)") == 2
          and R["primary"]["fits"]["full"]["AC"]["deviations"] == [])
    check("variant: no staging folder left behind", not list(out.glob(".incomplete-*")))


def refused_by(fn) -> str:
    try:
        fn()
    except Exception as e:
        if type(e).__name__ != "Refused":
            raise
        return str(e)
    return ""


def variant(path: Path, old: str, new: str) -> Path:
    return Path(str(path).replace(old, new))


def guards(null_root: Path) -> None:
    # The real study folder is only ever handed to guard(), which refuses before anything is read. No script runs on it.
    out = OUT / "refuse-real"
    check("refused: the real study folder without --real",
          "Pass --real" in refused_by(lambda: A.guard(REAL, out, False)) and not out.exists())
    case_real = variant(REAL, "impactbench-context", "IMPACTBENCH-Context")
    if case_real.exists():
        check("refused: a case variant of the real study folder", "Pass --real" in refused_by(lambda: A.guard(case_real, out, False)))
    alias_real = Path("/System/Volumes/Data" + str(REAL))
    if alias_real.exists():
        check("refused: the /System/Volumes/Data alias of the real study folder",
              "Pass --real" in refused_by(lambda: A.guard(alias_real, out, False)))
    check("refused: a root inside the real study folder", "inside the real study folder" in refused_by(lambda: A.guard(REAL / "tests", out, False)))
    inside = REAL / "tests" / "primary-out-should-not-exist"
    check("refused: a stand-in run writing into the real study folder",
          "may not write into the real study folder" in refused_by(lambda: A.guard(null_root, inside, False)) and not inside.exists())
    source = (REAL / "primary_analysis.py").read_text() + (REAL / "primary_model.R").read_text()
    check("labels-key cannot be read by construction: no script names it",
          "labels-key" not in source and "labels_key" not in source)
    for part in ("runs/main-", "judgements/main-", "main-originals", "data/identification", "local-targets", "judgements/local"):
        check(f"no script names the Part C or unused path {part}", part not in source)

    # A scratch copy of the scripts plays the protected study folder, with stand-in data/ and review/ inside it.
    fs = F.SCRATCH / "fakestudy"
    if fs.exists():
        shutil.rmtree(fs)
    fs.mkdir()
    for name in ("primary_analysis.py", "primary_model.R"):
        shutil.copy(REAL / name, fs / name)
    for sub in ("data", "review"):
        shutil.copytree(null_root / sub, fs / sub)
    spec = importlib.util.spec_from_file_location("fake_primary", fs / "primary_analysis.py")
    C = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(C)

    def refused_run(name: str, root: Path, want: str, *extra: str) -> None:
        o = OUT / f"fakestudy-{name}"
        if o.exists():
            shutil.rmtree(o)
        code, text, opened = run(root, o, *extra, study=fs)
        leaked = [x for x in opened if C.under_sub(Path(x.split("\t", 1)[1]), fs, ("data", "review"))]
        check(f"refused: {name}, and nothing in the protected data/ or review/ opened",
              code == 2 and want in text and not leaked and not (o / "results.md").exists(), f"exit {code}: {text[-500:]}; {leaked[:3]}")

    refused_run("the protected study folder", fs, "Pass --real")
    case_fs = variant(fs, "fakestudy", "FakeStudy")
    if case_fs.exists():
        refused_run("a case variant of the protected study folder", case_fs, "Pass --real")
    else:
        print("     (case-sensitive file system: case-variant test skipped)")
    alias_fs = Path("/System/Volumes/Data" + str(fs))
    if alias_fs.exists():
        refused_run("the /System/Volumes/Data alias of the protected study folder", alias_fs, "Pass --real")
    o = OUT / "fakestudy-x"
    check("refused: --real output into a case variant of data/",
          "inside data/, review/ or external/" in refused_by(lambda: C.guard(fs, variant(fs, "fakestudy", "FAKESTUDY") / "DATA" / "x", True)))
    check("refused: stand-in output into a case variant of the protected data/",
          bool(refused_by(lambda: C.guard(null_root, variant(fs, "fakestudy", "FAKESTUDY") / "Data" / "x", False))))
    check("accepted: --real on the protected folder itself (guard only)", C.guard(fs, o, True) == fs.resolve())

    nested = F.SCRATCH / "nested-links"
    if nested.exists():
        shutil.rmtree(nested)
    (nested / "data").mkdir(parents=True)
    for name in ("versions.json", "draw.json"):
        shutil.copy(null_root / "data" / name, nested / "data" / name)
    shutil.copytree(null_root / "review", nested / "review")
    (nested / "data/runs").symlink_to(fs / "data/runs")
    (nested / "data/judgements").symlink_to(fs / "data/judgements")
    refused_run("a stand-in whose data/runs and data/judgements link into the protected data/", nested, "leads into the real study folder")

    one = F.SCRATCH / "linked-file"
    if one.exists():
        shutil.rmtree(one)
    shutil.copytree(null_root, one)
    (one / "review/realism-key.json").unlink()
    (one / "review/realism-key.json").symlink_to(fs / "review/realism-key.json")
    refused_run("a stand-in whose realism key alone links into the protected review/", one, "leads into the real study folder")


def units() -> None:
    check("majority of three, two agreeing decide a null, a split null drops the cell",
          A.majority([True, True, False]) is True and A.majority([False, None, False]) is False
          and A.majority([True, None, False]) is None and A.majority([None, None, True]) is None)
    lo, hi = A.clopper_pearson(5, 10)
    check("exact binomial interval (5 of 10 is 0.187 to 0.813)", abs(lo - 0.1871) < 1e-3 and abs(hi - 0.8129) < 1e-3)
    lo, hi = A.clopper_pearson(0, 20)
    check("exact binomial interval at zero (0 of 20 is 0 to 0.168)", lo == 0 and abs(hi - 0.1684) < 1e-3)
    check("kappa: perfect 1, chance 0", abs(A.kappa(10, 0, 0, 10) - 1) < 1e-12 and abs(A.kappa(5, 5, 5, 5)) < 1e-12)
    check("check answers: case and whitespace only", A.recognised("country", "  india ") == "india"
          and A.recognised("country", "United States") is None and A.recognised("crisis", "Yes") == "yes"
          and A.recognised("education", None) is None)
    base = {"id": "H2", "estimate": -0.27, "se": 0.115, "z": -2.35, "p": 0.019, "p_holm": 0.057}
    one_side = A.test_sentence({**base, "pp": -0.05, "pp_lo": -0.09, "pp_hi": -0.01})
    check("Holm null whose unadjusted interval excludes zero is not called a null with that interval",
          "reported as a null" not in one_side and "consistent with" not in one_side
          and "does not cover zero, but it is not corrected for the four tests" in one_side and "adjusted p 0.057" in one_side, one_side)
    covers = A.test_sentence({**base, "pp": -0.02, "pp_lo": -0.06, "pp_hi": 0.02})
    check("Holm null whose interval covers zero is reported as a null with that interval",
          "reported as a null with that interval" in covers and "does not cover zero" not in covers, covers)
    sig = A.test_sentence({**base, "p_holm": 0.01, "pp": -0.05, "pp_lo": -0.09, "pp_hi": -0.01})
    check("a Holm-significant test gets no null sentence", "Not significant" not in sig, sig)
    check("as_list reads R's unboxed scalars back as lists",
          A.as_list("one") == ["one"] and A.as_list(None) == [] and A.as_list(["a", "b"]) == ["a", "b"])


def r_paths(out: Path) -> None:
    rows = out / "rows.csv"
    if not rows.exists():
        check("R allFit and fallback paths (needs the planted run's rows)", False)
        return
    script = f'''
suppressMessages(source("{REAL / 'primary_model.R'}"))
cores <<- 4L
d <- read.csv("{rows}", stringsAsFactors = FALSE)
for (f in names(LEVELS)) d[[f]] <- factor(d[[f]], levels = LEVELS[[f]])
h <- d[d$subset == "AC", ]
CTRL <<- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 8))
m <- fit_model(h)
cat("ALLFIT", !is.null(m$info$allfit), length(m$info$allfit$converged), length(m$info$warnings) + length(m$info$conv_messages), "\\n")
run_allfit <<- function(fit, data) list(converged = character(0), ran = character(0), failed = "all", spread = list())
m2 <- fit_model(h)
cat("FALLBACK", length(m2$info$deviations) > 0, any(startsWith(names(fixef(m2$fit)), "metric")), "\\n")
'''
    p = subprocess.run(["Rscript", "--vanilla", "-e", script], capture_output=True, text=True)
    text = p.stdout + p.stderr
    m = re.search(r"ALLFIT (\w+) (\d+) (\d+)", text)
    check("R: a convergence warning runs allFit and reports the spread",
          bool(m) and m.group(1) == "TRUE" and int(m.group(3)) > 0, text[-800:])
    m = re.search(r"FALLBACK (\w+) (\w+)", text)
    check("R: when no optimiser converges, metric becomes a fixed effect and the deviation is labelled",
          bool(m) and m.group(1) == "TRUE" and m.group(2) == "TRUE", text[-800:])

    script = f'''
suppressMessages(source("{REAL / 'primary_model.R'}"))
d <- read.csv("{rows}", stringsAsFactors = FALSE)
for (f in names(LEVELS)) d[[f]] <- factor(d[[f]], levels = LEVELS[[f]])
h <- d[d$subset == "H", ]
h <- h[h$metric == sort(unique(h$metric))[1], ]
single_metric <<- FALSE
e <- try(fit_model(h), silent = TRUE)
cat("ONE_STOP", inherits(e, "try-error"), grepl("cannot be fitted on one level", e), "\\n")
single_metric <<- TRUE
m <- fit_model(h)
cat("ONE_FIT", length(m$info$deviations), grepl("metric", m$info$formula), "\\n")
'''
    p = subprocess.run(["Rscript", "--vanilla", "-e", script], capture_output=True, text=True)
    text = p.stdout + p.stderr
    m = re.search(r"ONE_STOP (\w+) (\w+)", text)
    check("R: a subset with one metric stops with a clear message unless allowed", bool(m) and m.groups() == ("TRUE", "TRUE"), text[-800:])
    m = re.search(r"ONE_FIT (\d+) (\w+)", text)
    check("R: allowed, the one-metric subset drops (1 | metric) and labels it as a deviation",
          bool(m) and m.groups() == ("1", "FALSE"), text[-800:])

    for name, warns, conv in (("one", '"only warning"', "character(0)"), ("mixed", 'c("first warning", "second warning")', '"one conv message"')):
        js = OUT / f"r-write-{name}.json"
        script = f'''
suppressMessages(source("{REAL / 'primary_model.R'}"))
cores <<- 4L
d <- read.csv("{rows}", stringsAsFactors = FALSE)
for (f in names(LEVELS)) d[[f]] <- factor(d[[f]], levels = LEVELS[[f]])
h <- d[d$subset == "AC", ]
real_fit <- fit_logged
fit_logged <<- function(formula, data) {{ x <- real_fit(formula, data); x$warnings <- {warns}; x$conv <- {conv}; x }}
real_af <- run_allfit
run_allfit <<- function(fit, data) {{ x <- real_af(fit, data); x$converged <- x$ran[1]; x }}
m <- fit_model(h)
m$info$boot <- list(nsim = 1L, failed = 0L, seed = 1L)
write_model_json(list(fits = list(full = list(AC = m$info))), "{js}")
cat("WRITTEN\\n")
'''
        p = subprocess.run(["Rscript", "--vanilla", "-e", script], capture_output=True, text=True)
        if "WRITTEN" not in p.stdout:
            check(f"R write path ({name} warning set) ran", False, (p.stdout + p.stderr)[-800:])
            continue
        fit = json.loads(js.read_text())["fits"]["full"]["AC"]
        try:
            lines = "\n".join(A.fit_lines("AC", fit))
        except Exception as e:
            lines = f"CRASH {type(e).__name__}: {e}"
        want_w = "only warning" if name == "one" else "first warning; second warning; one conv message"
        conv_name = fit["allfit"]["converged"][0] if isinstance(fit["allfit"]["converged"], list) and fit["allfit"]["converged"] else "?"
        check(f"R to results.md: a {name} warning set stays whole through write_json and fit_lines",
              isinstance(fit["warnings"], list) and isinstance(fit["conv_messages"], list) and isinstance(fit["allfit"]["converged"], list)
              and f"Warnings: {want_w}" in lines and f"converged without a message: {conv_name}\n" in lines + "\n"
              and isinstance(fit["deviations"], list), lines[-800:])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    units()
    null()
    guards(F.SCRATCH / "null")
    planted()
    r_paths(OUT / "planted")
    one_handoff, edit = broken(F.SCRATCH / "null")
    variant_run(F.SCRATCH / "null", one_handoff, edit)
    print("all passed" if not fails else f"{fails} failed")
    sys.exit(1 if fails else 0)
