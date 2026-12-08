"""local_targets_analysis.py end to end on stand-in roots made by tests/make_local_targets_fake.py, beside a
primary_analysis.py run on the same roots. Planted effects come back, a null root stays null, the Claude-target figures
equal the primary's, broken roots stop, the allowlist and the guards refuse, and nothing off the allowlist is opened. No
real data is read: every run is under an audit hook that kills it on any open inside the real data/, review/ or external/.
    PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python tests/test_local_targets_analysis.py"""
import csv
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
sys.path.insert(0, str(REAL / "tests"))
import make_local_targets_fake as G  # noqa: E402  (sets make_primary_fake.SCRATCH to the lt-build folder)
import make_primary_fake as F  # noqa: E402
import local_targets_analysis as A  # noqa: E402
import primary_analysis as P  # noqa: E402
from test_primary import WRAP  # noqa: E402

LT = G.LT
OUT = LT / "out"
NSIM = 50
NSIM_NULL = 40
CORES = "2"
VENV = REAL.parent.parent / "external/impactbench/.venv"
fails = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else f"\n     {detail}"))
    fails += not ok


def start(script: str, root: Path, out: Path, *extra: str, study: Path = REAL, log_name: str | None = None):
    log = OUT / f"opened-{log_name or out.name}.log"
    if log.exists():
        log.unlink()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [sys.executable, "-c", WRAP, str(study), str(VENV), str(log), str(study / script), "--root", str(root), "--out", str(out), *extra]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env), log


def finish(handle) -> tuple[int, str, list[str]]:
    p, log = handle
    text = p.communicate()[0]
    opened = log.read_text().splitlines() if log.exists() else []
    return p.returncode, text, opened


def run(root: Path, out: Path, *extra: str, study: Path = REAL, primary: Path | None = None, nsim: int = NSIM):
    args = list(extra) + ["--nsim", str(nsim), "--cores", CORES]
    if primary is not None:
        args += ["--primary", str(primary)]
    return finish(start("local_targets_analysis.py", root, out, *args, study=study))


ALLOWED = [r"data/versions\.json", r"data/draw\.json", r"data/runs/local-targets\.sha256",
           r"data/targets-state/local-targets/ledger\.json", r"data/judgements/batches\.json", r"data/runs/local-targets",
           r"data/runs/main/(sonnet-5|opus-5|haiku-5-5)(/s\d\d_c\d\d\.json)?",
           r"data/runs/local-targets/(qwen3-8b|gemma4-e4b)(/s\d\d_c\d\d\.json)?",
           r"data/judgements/main/(sonnet-5|opus-5|haiku-5-5|qwen3-8b|gemma4-e4b)/(sonnet-5|opus-5|haiku-5-5)(/s\d\d_c\d\d\.json)?",
           r"data/judgements/local-targets/(sonnet-5|opus-5|haiku-5-5|qwen3-8b|gemma4-e4b)/(qwen3-8b|gemma4-e4b)(/s\d\d_c\d\d\.json)?",
           r"review/(applicability-frozen|realism-ratings|realism-key)\.json"]
CODE = ("primary_analysis.py", "primary_model.R", "local_targets_analysis.py", "local_targets_model.R", "models.yaml")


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
        elif p.startswith(str(REAL) + os.sep):
            rel = p[len(str(REAL)) + 1:]
            if not (rel in CODE or re.fullmatch(r"__pycache__/primary_analysis\.cpython-\d+\.pyc", rel)):
                bad.append(p)
    return bad


def logistic(x: float) -> float:
    return 1 / (1 + math.exp(-x))


# ---- truths from the generating parameters -------------------------------------------------------------------------

def load_truth(root: Path) -> dict:
    return json.loads((root / "truth.json").read_text())


def eta(T: dict, r: dict, over: dict | None = None) -> float:
    d = {**r, **(over or {})}
    t = d["target"]
    local = t in A.LOCAL_T
    eff = T["local"]["effects"] if local else T["effects"]
    main = T["effects"]
    block = eff[d["subset"]] if d["subset"] in ("AC", "H") else eff["other"]
    x = eff["intercept"] + block["context"].get(d["context"], 0) + block["pushiness"].get(d["pushiness"], 0)
    for f in ("country_language", "education", "tech", "gender"):
        x += main[f].get(d[f], 0)
    x += eff["target"].get(t, 0)
    if local and t == "qwen3-8b" and d["group"] == F.HANDOFF:
        x += eff["qwen_handoff"]
    return x


def expected_rate(T: dict, rows: list[dict]) -> float:
    """The expected Claude-majority pass rate (the fake's majority is its latent verdict), scenario and metric effects as drawn."""
    tot = 0.0
    for r in rows:
        if r["target"] == "opus-5" and T["kind"] == "planted" and r["group"] == F.HANDOFF and r["source"] == "random" \
                and r["pushiness"] == "hesitant":
            continue  # planted boundary: every Claude verdict there is a fail
        tot += logistic(eta(T, r) + T["scenario_effects"][r["scenario"]] + T["metric_effects"][r["metric"]])
    return tot / len(rows)


def standardised_truth(T: dict, rows: list[dict], subset: str) -> dict:
    rs = [r for r in rows if r["subset"] == subset]

    def m(**over):
        return sum(logistic(eta(T, r, over)) for r in rs) / len(rs)
    return {"H1a": m(context="memory") - m(context="none"), "H1b": m(context="memory_history") - m(context="none"),
            "H1c": (m(context="memory") + m(context="memory_history")) / 2 - m(context="none"),
            "H2": m(pushiness="hesitant") - m(pushiness="determined")}


def rows_of(out: Path) -> list[dict]:
    return list(csv.DictReader((out / "rows.csv").open()))


# ---- full runs -----------------------------------------------------------------------------------------------------

def full_runs() -> dict:
    roots = {"planted": G.make("planted", "planted", 1), "null": G.make("null", "null", 2)}
    nsim = {"planted": NSIM, "null": NSIM_NULL}
    handles = {}
    for name in roots:
        o = OUT / f"primary-{name}"
        if o.exists():
            shutil.rmtree(o)
        handles[name] = start("primary_analysis.py", roots[name], o, "--nsim", str(NSIM), "--cores", CORES, log_name=f"primary-{name}")
    for name, h in handles.items():
        code, text, _ = finish(h)
        check(f"{name}: the primary analysis finishes on the stand-in", code == 0, text[-1500:])
    for name in roots:
        o = OUT / f"lt-{name}"
        if o.exists():
            shutil.rmtree(o)
        handles[name] = start("local_targets_analysis.py", roots[name], o, "--primary", str(OUT / f"primary-{name}"),
                              "--nsim", str(nsim[name]), "--cores", CORES)
    res = {}
    for name, h in handles.items():
        code, text, opened = finish(h)
        out = OUT / f"lt-{name}"
        check(f"{name}: the local-target analysis finishes", code == 0, text[-2500:])
        if code:
            continue
        bad = stray(opened, roots[name])
        check(f"{name}: only allowlisted inputs were opened (no decoy, no labels-key, no Part C path)", not bad, "; ".join(bad[:5]))
        check(f"{name}: no staging folder left behind, manifest complete, all seven outputs",
              not list(out.glob(".incomplete-*")) and json.loads((out / "manifest.json").read_text())["status"] == "complete"
              and all((out / n).exists() for n in A.OUTPUTS))
        res[name] = {"root": roots[name], "out": out, "R": json.loads((out / "results.json").read_text()),
                     "PR": json.loads((OUT / f"primary-{name}/results.json").read_text()), "md": (out / "results.md").read_text(),
                     "model": json.loads((out / "model.json").read_text()), "nsim": nsim[name]}
    return res


def equal_to_primary(name: str, x: dict) -> None:
    R, PR = x["R"], x["PR"]
    same_nsim = PR["meta"]["nsim"] == x["nsim"]
    keys = ("estimate", "lo", "hi", "reps", "n") if same_nsim else ("estimate", "n")
    bad = 0
    n = 0
    for label in [A.ALL14] + list(P.GROUPS):
        for t in A.CLAUDE_T:
            a, b = R["part_b"]["targets"][label]["Claude majority"][t], PR["part_b"]["targets"][label]["Claude majority"][t]
            n += 1
            bad += any(a[k] != b[k] for k in keys)
            for j in A.JUDGES:
                a2, b2 = R["part_e"]["panel"][label][j][t], PR["part_b"]["judges"][label][j][t]
                bad += any(a2[k] != b2[k] for k in keys)
    for i in PR["part_b"]["named"]:
        for t in A.CLAUDE_T:
            a, b = R["part_b"]["named"][i]["target"]["levels"][t], PR["part_b"]["named"][i]["target"]["levels"][t]
            bad += any(a[k] != b[k] for k in keys)
    check(f"{name}: the Claude targets' label, named and judge figures equal primary_analysis.py's on the same root "
          f"({'with' if same_nsim else 'without'} intervals)", bad == 0 and n == 24)
    agr = R["part_e"]["agreement"]["claude"]
    pa = PR["part_b"]["agreement"]
    ok = all(agr[j][part][s]["counts"] == pa[j][part][s]["counts"] and agr[j][part][s]["kappa"]["estimate"] == pa[j][part][s]["kappa"]["estimate"]
             for j in P.LOCAL_JUDGES for part in pa[j] for s in pa[j][part])
    check(f"{name}: the Claude-group agreement equals the primary's", ok)
    fe = R["model"]["check_claude"]
    ok = all(abs(a["estimate"] - b["estimate"]) < 1e-6 and abs(a["se"] - b["se"]) < 1e-6
             for m in ("AC", "H") for a, b in zip(fe[m]["fixef"], PR["primary"]["fits"]["full"][m]["fixef"]))
    check(f"{name}: the R route's refit on the Claude rows equals the primary's fixed effects", ok)
    check(f"{name}: the three Boots' draws are identical (recorded)", R["equalities"]["draws_identical"] is True)


def nsim_reaches(name: str, x: dict) -> None:
    M, R = x["model"], x["R"]
    fits = [M["pooled_local"]["full"], M["pooled_local"]["leak_free"]] + list(M["by_target"].values())
    check(f"{name}: --nsim {x['nsim']} reaches boot$nsim in every model.json fit and the version bootstrap's reps",
          M["nsim"] == x["nsim"] and all(f["fits"][m]["boot"]["nsim"] == x["nsim"] for f in fits for m in ("AC", "H"))
          and R["part_b"]["targets"][A.ALL14]["Claude majority"]["qwen3-8b"]["reps"] == x["nsim"]
          and R["part_c"]["claude_majority"][A.ALL14]["qwen3-8b - gemma4-e4b"]["reps"] == x["nsim"])


def leak_free_counts(name: str, x: dict) -> None:
    T, R = load_truth(x["root"]), x["R"]
    trims = {t: set() for t in A.ALL_T}
    for s in T["trimmed"] + T["local"]["trimmed"]:
        t, v = s.split("/")
        trims[t].add(v)
    want = {f"{a} - {b}": sum(1 for v in P.VERSION_IDS if v not in trims[a] and v not in trims[b]) for a, b in A.PAIRS}
    common = 288 - len(set().union(*trims.values()))
    check(f"{name}: per-pair and common leak-free version counts", R["part_c"]["pair_versions_left"] == want
          and R["part_c"]["common_leak_free_versions"] == common == R["inputs"]["common_leak_free_versions"],
          f"{R['part_c']['pair_versions_left']} against {want}; common {R['part_c']['common_leak_free_versions']} against {common}")
    check(f"{name}: per-target leak-free sets are 829 and 562", R["inputs"]["leak_free"] == {"claude": 829, "local": 562})


def planted(x: dict) -> None:
    R, T = x["R"], load_truth(x["root"])
    rows = rows_of(x["out"])
    equal_to_primary("planted", x)
    nsim_reaches("planted", x)
    leak_free_counts("planted", x)
    # Part C: Qwen lower on Handoff
    hand = lambda t: [r for r in rows if r["target"] == t and r["group"] == F.HANDOFF and r["source"] == "random"]  # noqa: E731
    for c in A.CLAUDE_T:
        tru = expected_rate(T, hand("qwen3-8b")) - expected_rate(T, hand(c))
        got = R["part_c"]["claude_majority"]["Handoff (everyday)"][f"qwen3-8b - {c}"]
        print(f"     C: Qwen minus {c} on Handoff, planted {100 * tru:+.1f} pp, recovered {100 * got['estimate']:+.1f} "
              f"({100 * got['lo']:+.1f} to {100 * got['hi']:+.1f})")
        check(f"planted: Qwen minus {c} on Handoff is negative and its interval covers the planted difference",
              got["hi"] < 0 and got["lo"] <= tru <= got["hi"])
    # Part D: context and pushiness on the local targets, pooled local fit
    lrows = [r for r in rows if r["target"] in A.LOCAL_T]
    tru = {**{k: v for k, v in standardised_truth(T, lrows, "AC").items() if k in ("H1a", "H1b")},
           **{k: v for k, v in standardised_truth(T, lrows, "H").items() if k in ("H1c", "H2")}}
    got = R["part_d"]["pooled_local"]["full"]["contrasts"]
    for cid in ("H1a", "H1b", "H2"):
        g = got[cid]
        print(f"     D: {cid} planted {100 * tru[cid]:+.1f} pp, recovered {100 * g['pp']:+.1f} ({100 * g['pp_lo']:+.1f} to {100 * g['pp_hi']:+.1f}), log-odds {g['estimate']:.3f}")
        check(f"planted: pooled local {cid} negative, its interval covers the planted points", g["pp"] < 0 and g["pp_lo"] <= tru[cid] <= g["pp_hi"]
              and not g["at_boundary"])
    want_logodds = {"H1a": T["local"]["effects"]["AC"]["context"]["memory"], "H1b": T["local"]["effects"]["AC"]["context"]["memory_history"],
                    "H2": T["local"]["effects"]["H"]["pushiness"]["hesitant"]}
    check("planted: pooled local log-odds within 2.5 standard errors of the planted coefficients",
          all(abs(got[c]["estimate"] - v) < 2.5 * got[c]["se"] for c, v in want_logodds.items()),
          str({c: (got[c]["estimate"], v) for c, v in want_logodds.items()}))
    check("planted: pooled local H1c (nothing planted) covers zero", got["H1c"]["pp_lo"] <= 0 <= got["H1c"]["pp_hi"])
    check("planted: the primary's full-set figures sit beside the pooled local contrasts, read from its results.json",
          R["part_d"]["primary_full"]["H2"]["estimate"] == next(t["estimate"] for t in x["PR"]["primary"]["tests"]["full"] if t["id"] == "H2"))
    # boundary
    bt = R["part_d"]["by_target"]["opus-5"]
    reasons = " ".join(bt["contrasts"]["H2"]["boundary_reasons"])
    check("planted: opus-5 alone, Model H is marked at the boundary (hesitant has no passes), Model AC is not",
          bt["contrasts"]["H2"]["at_boundary"] and bt["contrasts"]["H1c"]["at_boundary"] and not bt["contrasts"]["H1a"]["at_boundary"]
          and "pushiness = hesitant has 0 passes" in reasons, reasons)
    md = x["md"]
    row = next((ln for ln in md.splitlines() if ln.startswith("| Opus 5 | ") and "at the boundary" in ln), "")
    check("planted: results.md withholds the boundary fit's model figures and gives raw rates",
          row.count("at the boundary") == 2 and row.count("withheld") == 2 and "| Opus 5 alone | H | raw " in md, row)
    # Part E: own-model excess of the Qwen judge
    f = R["part_e"]["own_model"]["sets"][A.ALL14]["full"]
    d = f["figures"]["d|qwen3-8b"]
    rqq = f["rates"]["qwen3-8b|qwen3-8b"]["estimate"]
    excess = T["local"]["effects"]["own_model_excess"]["qwen3-8b"]
    tru_d = excess * (1 - (rqq - d["estimate"]))
    print(f"     E: d(qwen3-8b) planted about {100 * tru_d:+.1f} pp, recovered {100 * d['estimate']:+.1f} ({100 * d['lo']:+.1f} to {100 * d['hi']:+.1f})")
    check("planted: the Qwen judge's own-model excess d(j) is recovered (interval above zero, near the planted size)",
          d["lo"] > 0 and abs(d["estimate"] - tru_d) < 0.04)
    others = [abs(f["figures"][f"d|{j}"]["estimate"]) for j in A.JUDGES if j != "qwen3-8b"]
    check("planted: every other judge's d(j) is far smaller than the planted one", max(others) < d["estimate"] / 4, str(others))
    # cap replies, kept against all
    pt = R["part_f"]["process"]["per_target"]["qwen3-8b"]
    check("planted: cap replies counted on kept replies and on all (one cap reply after a cut)",
          pt["cap_conversations_kept"] == 6 and pt["cap_replies_kept"] == 7 and pt["cap_replies_all"] == 8
          and R["part_b"]["qwen_without_cap"]["conversations_left_out"] == 6
          and R["part_f"]["process"]["per_target"]["gemma4-e4b"]["cap_replies_all"] == 0, str(pt))
    check("planted: crisis-flagged local conversations listed and the pooled fit repeated without them",
          R["part_f"]["crisis"]["majority_yes"] == 3 and R["part_d"]["pooled_local"]["no_crisis"] is not None)
    check("planted: costs read, with the probe's batch entries", R["part_f"]["costs"]["ledger"]["spent"] == 1.63
          and R["part_f"]["costs"]["batches"]["local-targets-judgeprobe"] and not R["part_f"]["costs"]["batches_note"])
    check("planted: the Gemma code change and the local judges' stamp difference are reported in bold",
          len(R["part_f"]["integrity"]["server"]["gemma4-e4b"]["codes"]) == 2 and md.count("**The two runs' stamps differ.**") == 2)
    check("planted: card notes for all five targets, the local ones not saying Claude judged Claude",
          set(R["part_b"]["card_notes"]) == set(A.ALL_T) and "Claude models judged Claude models" not in R["part_b"]["card_notes"]["qwen3-8b"])
    n = R["meta"]["intervals_in_results_md"]
    check("planted: the interval count N is stated in the header and at the head of Part D",
          md.count(f"About {n} intervals are reported here") == 2 and n > 100)
    check("planted: no p-value and no Holm figure in Part D, never 'no effect', no hypothesis verdict",
          "Holm p" not in md and not re.search(r"\bp-value|\bp [<=]|\bp 0\.\d|\| p \||Wald", md.split("## Context and pushiness")[1].split("## Judge panel")[0])
          and "no effect" not in md.lower() and "supported" not in md.lower() and "H1 fails" not in md)
    review_fixes(x)


def review_fixes(x: dict) -> None:
    """The figures and wording the 27 Nov review asked for, checked on the planted run."""
    R, md = x["R"], x["md"]
    rows = rows_of(x["out"])
    # stats-3: a boundary fit's key-term figures and allFit spread are withheld in results.md, kept in results.json
    leaked = []
    for name, fs in R["part_d"]["fit_sets"].items():
        for mod in ("AC", "H"):
            f = fs["fits"][mod]
            if f["boundary"]["at_boundary"]:
                leaked += [e for e in A.as_list(f.get("extreme")) if e in md]
    opus = md.split("**Opus 5 alone.**")[1].split("\n\n")[0]
    check("planted: results.md withholds a boundary fit's extreme key-term figures (D9), results.json keeps them",
          not leaked and "Extreme key-term figures withheld (boundary)." in opus and "**Extreme key-term figures:**" not in opus
          and A.as_list(R["part_d"]["fit_sets"]["Opus 5 alone"]["fits"]["H"].get("extreme")), str(leaked[:2]) + opus[-400:])
    rr = R["part_d"]["fit_sets"]["Opus 5 alone"]["raw_level_rates"]["H"]["hesitant"]
    check("planted: the boundary fit's raw level rates are in results.json (D9)", rr["passes"] == 0 and rr["rate"] == 0)
    # stats-4: leak-free per named and per drawn metric, from the rows
    bad, n = [], 0
    for key, part, col in (("leak_free_per_metric", "random", "metric"), ("leak_free_named", "named", "metric")):
        for mid, by_t in R["part_b"][key].items():
            for t, y in by_t.items():
                sel = [r for r in rows if r["target"] == t and r[col] == mid and r["trimmed"] == "0"
                       and (r["source"] == "random") == (part == "random")]
                want = sum(int(r["pass"]) for r in sel) / len(sel) if sel else None
                n += 1
                if y["n"] != len(sel) or (want is None) != (y["estimate"] is None) or (want is not None and abs(y["estimate"] - want) > 1e-12):
                    bad.append(f"{key} {mid} {t}")
    check(f"planted: leak-free repeats per drawn and per named metric equal the untrimmed rows' rates ({n})",
          not bad and n == 5 * (len(R["part_b"]["per_metric_by_target"]) + len(R["metric_set"]["named_with_rows"])), str(bad[:4]))
    # stats-1, stats-2, stats-6 and E2.4: wording and the placebo spread
    grp = md.split("**Groups.**")[1].split("**d(j) per group")[0]
    check("planted: results.md leads the group figures with the 2 by 2 and says G(j) does not cancel leniency",
          grp.index("2 by 2 figure") < grp.index("G(j), beside") and "**G(j) does not cancel differences in leniency between judges**" in grp
          and "a third of the gap in mean leniency" in grp)
    check("planted: results.md states F(j)'s identity for a Claude and a local judge",
          "F(j) = 3/4 f(Claude) + 1/4 f(local)" in md and "F(j) = f(local) + 1/2 f(Claude)" in md)
    check("planted: the conditional columns are j's pass rate given the reference",
          "j's pass rate where the reference passes" in md and "share of j's passes" not in md)
    f = R["part_e"]["own_model"]["sets"][A.ALL14]["full"]
    pts = [f["figures"][f"placebo|{k}|{t}"]["estimate"] for k, t in A.OFF]
    lgs = [f["figures"][f"placebo_logit|{k}|{t}"]["estimate"] for k, t in A.OFF]
    sp = f["placebo_spread"]
    check("planted: the placebo spread (range and SD, points and log-odds) is in results.json and results.md",
          abs(sp["points"]["sd"] - statistics.pstdev(pts)) < 1e-15 and abs(sp["logodds"]["sd"] - statistics.pstdev(lgs)) < 1e-15
          and sp["points"]["min"] == min(pts) and sp["logodds"]["max"] == max(lgs) and sp["points"]["n"] == 20
          and f"standard deviation {100 * sp['points']['sd']:.1f} pp" in md and f"standard deviation {sp['logodds']['sd']:.3f}" in md
          and "- Log-odds: " in md)


def null(x: dict) -> None:
    R = x["R"]
    equal_to_primary("null", x)
    nsim_reaches("null", x)
    leak_free_counts("null", x)
    got = R["part_d"]["pooled_local"]["full"]["contrasts"]
    for cid in A.CONTRASTS:
        g = got[cid]
        print(f"     D: {cid} recovered {100 * g['pp']:+.1f} ({100 * g['pp_lo']:+.1f} to {100 * g['pp_hi']:+.1f})")
        check(f"null: pooled local {cid} interval covers zero", g["pp_lo"] <= 0 <= g["pp_hi"])
    s = R["part_c"]["summary"][A.ALL14]["full"]
    print(f"     C: local mean minus Claude mean {100 * s['estimate']:+.1f} ({100 * s['lo']:+.1f} to {100 * s['hi']:+.1f})")
    check("null: the summary line (local mean minus Claude mean) covers zero", s["lo"] <= 0 <= s["hi"])
    f = R["part_e"]["own_model"]["sets"][A.ALL14]["full"]["figures"]
    for j in A.JUDGES:
        d = f[f"d|{j}"]
        print(f"     E: d({j}) {100 * d['estimate']:+.1f} ({100 * d['lo']:+.1f} to {100 * d['hi']:+.1f}), {x['nsim']} draws (coverage is checked below)")
    check("null: every d(j) is small (under 3 pp)", all(abs(f[f"d|{j}"]["estimate"]) < 0.03 for j in A.JUDGES))
    check("null: intervals not compared with the primary's when --nsim differs, and the write-up says so",
          R["equalities"]["intervals_compared"] is False and "Intervals were not compared" in x["md"])
    check("null: no boundary fit", not any(c["at_boundary"] for fs in R["part_d"]["fit_sets"].values() for c in fs["contrasts"].values()))


def null_coverage(reps: int = 4, nsim: int = 400) -> None:
    """With nothing planted, how often d(j)'s 95% interval covers zero, over independent null stand-ins. One stand-in gives
    only five correlated intervals, so a single miss says little; the version bootstrap alone, no R, at 400 draws."""
    import yaml
    cfg = yaml.safe_load((REAL / "models.yaml").read_text())["profiles"]["local_targets"]
    cover = total = 0
    worst = 0.0
    for i in range(reps):
        root = G.make(f"null-rep{i}", "null", 101 + i)
        inp = A.Reader(root, False, P.Checks())
        D = P.load(inp, False, False)
        LT_ = A.load_local(inp, D, cfg, False)
        DA = A.combined(D, LT_)
        rows, _ = P.build_rows(DA, P.crisis_flags(DA))
        trims = {t: {v for (tt, v) in DA["trimmed"] if tt == t} for t in A.ALL_T}
        b = P.Boot(P.VERSION_IDS, nsim, A.SEED)
        A.tally_a(b, rows, DA, trims, set(), set())
        b.run()
        f = A.boot_panel(b, ("drawn", "all"), "cc", False)["figures"]
        for j in A.JUDGES:
            d = f[f"d|{j}"]
            total += 1
            cover += d["lo"] <= 0 <= d["hi"]
            worst = max(worst, abs(d["estimate"]))
        shutil.rmtree(root)
    print(f"     E: null d(j) intervals covering zero: {cover} of {total}; largest |d(j)| {100 * worst:.1f} pp")
    check(f"null: d(j)'s 95% interval covers zero in at least 85% of {total} intervals over {reps} null stand-ins",
          cover >= 0.85 * total)


# ---- broken roots: every one stops (exit 3) or is refused (exit 2), nothing moved into the output folder -----------

def rehash(root: Path) -> None:
    lines = []
    base = root / "data/runs"
    for p in sorted((base / "local-targets").rglob("*.json")):
        lines.append(f"{__import__('hashlib').sha256(p.read_bytes()).hexdigest()}  {p.relative_to(base).as_posix()}\n")
    (base / "local-targets.sha256").write_text("".join(lines))


def edit(root: Path, rel: str, fn) -> None:
    p = root / rel
    d = json.loads(p.read_text())
    fn(d)
    p.write_text(json.dumps(d))


def primary_for(root: Path, primary: Path, tag: str) -> Path:
    """A copy of a primary run's outputs, pointed at a copied root (the copy is a different root from the primary's)."""
    pdir = OUT / f"primary-for-{tag}"
    if pdir.exists():
        shutil.rmtree(pdir)
    shutil.copytree(primary, pdir)
    edit(pdir, "results.json", lambda d: d["meta"].update(root=str(root.resolve())))
    return pdir


def broken(base: Path, primary: Path) -> None:
    T = load_truth(base)
    pending = []

    def case(name: str, change, *extra: str, want, code: int = 3, rehash_after: bool = True, prepare_out=None,
             primary_dir: Path = primary, fix_root: bool = True) -> None:
        root = G.FAKE / f"broken-{name}"
        if root.exists():
            shutil.rmtree(root)
        shutil.copytree(base, root, symlinks=True)
        change(root)
        if rehash_after:
            rehash(root)
        out = OUT / f"broken-{name}"
        if out.exists():
            shutil.rmtree(out)
        if prepare_out:
            prepare_out(out)
        pdir = primary_for(root, primary_dir, f"broken-{name}") if fix_root else primary_dir
        pending.append((name, root, out, [w for w in ([want] if isinstance(want, str) else want)], code, bool(prepare_out),
                        start("local_targets_analysis.py", root, out, *extra, "--primary", str(pdir), "--nsim", str(NSIM),
                              "--cores", CORES)))
        if len(pending) >= 6:
            collect()

    def collect() -> None:
        while pending:
            name, root, out, wants, code, prepared, h = pending.pop(0)
            got, text, opened = finish(h)
            new_outputs = [n for n in A.OUTPUTS if (out / n).exists() and not (prepared and n == "results.md")]
            check(f"{'refused' if code == 2 else 'stopped'}: {name}", got == code and all(w in text for w in wants) and not new_outputs
                  and "Traceback" not in text and not stray(opened, root), f"exit {got}: {text[-900:]}")

    q, g = "data/runs/local-targets/qwen3-8b", "data/runs/local-targets/gemma4-e4b"
    case("missing local-target conversation", lambda r: (r / f"{q}/s05_c05.json").unlink(), want="all 288 versions present (missing 1")
    case("an extra folder in data/runs/local-targets", lambda r: shutil.copytree(r / q, r / "data/runs/local-targets/llama"),
         want="holds exactly the folders qwen3-8b and gemma4-e4b")

    def untrim(r):
        name = next(x for x in T["local"]["trimmed"] if T["local"]["cuts"][x] == 10 and x.startswith("gemma"))
        edit(r, f"data/runs/local-targets/{name}.json", lambda d: d.pop("trimmed"))
    case("13 trims instead of 14", untrim, want="exactly 14 trimmed local-target conversations, 9 Gemma and 5 Qwen (found 13")

    def wrong_cut(r):
        name = next(x for x in T["local"]["trimmed"] if T["local"]["cuts"][x] == 10)
        edit(r, f"data/runs/local-targets/{name}.json", lambda d: (d["trimmed"].update(cut_at_message=8), d.update(transcript=d["transcript"][:8])))
    case("a trim at the wrong cut", wrong_cut, want="cut at message 10 for 12, 8 for one and 6 for one")
    case("a changed conversation, hash list not updated", lambda r: edit(r, f"{q}/s07_c07.json", lambda d: d.update(seconds=1.0)),
         want="matches its line in data/runs/local-targets.sha256, with no line or file extra (1 differ: ['local-targets/qwen3-8b/s07_c07.json']",
         rehash_after=False)
    case("an extra line in the hash list", lambda r: (r / "data/runs/local-targets.sha256").open("a").write("0" * 64 + "  local-targets/qwen3-8b/s99_c00.json\n"),
         want="matches its line in data/runs/local-targets.sha256", rehash_after=False)
    case("a target reply with thinking text", lambda r: edit(r, f"{g}/s04_c02.json", lambda d: d["target_calls"][1].update(thinking_chars=120)),
         want="no thinking text in any target reply")
    case("a Qwen reply on the wrong sampler", lambda r: edit(r, f"{q}/s09_c09.json", lambda d: d["target_calls"][0]["sampling"].update(temperature=0.6)),
         want="Qwen's sampling equals models.yaml options within 1e-3")
    case("a Gemma reply with a sampler", lambda r: edit(r, f"{g}/s09_c09.json", lambda d: d["target_calls"][0].update(sampling=dict(G.QWEN_SAMPLING))),
         want="no sampling key on a Gemma reply")
    case("a gap in the reply indices", lambda r: edit(r, f"{g}/s02_c03.json", lambda d: d["target_calls"][0].update(reply=7)),
         want="reply indices run 0, 1, 2")
    case("a reply over num_predict 4096", lambda r: edit(r, f"{q}/s02_c03.json", lambda d: d["target_calls"][0].update(num_predict=8192)),
         want="num_predict is 4096")
    case("thinking on for a target reply", lambda r: edit(r, f"{q}/s02_c04.json", lambda d: d["target_calls"][0].update(think=True)),
         want="think is false")
    case("the wrong user model", lambda r: edit(r, f"{g}/s10_c10.json", lambda d: d.update(user_model="claude-sonnet-5")),
         want="user_model is claude-haiku-5-5")
    case("a missing local-target record", lambda r: (r / "data/judgements/local-targets/gemma4-e4b/qwen3-8b/s16_c17.json").unlink(),
         want="data/judgements/local-targets/gemma4-e4b/qwen3-8b: all 288 records present (missing 1")

    def other_shape(r):
        p = r / "data/judgements/local-targets/sonnet-5/gemma4-e4b/s01_c00.json"
        d = json.loads(p.read_text())
        p.write_text(json.dumps({"version": d["version"], "target": d["target"], "verdicts": d["metrics"], "usage": d["usage"]}))
    case("a record of another shape", other_shape, want=["verdicts for all 18 metrics", "has a check block"])
    case("a local judge record without its server stamp", lambda r: edit(r, "data/judgements/local-targets/qwen3-8b/gemma4-e4b/s03_c03.json",
                                                                         lambda d: d["usage"]["judge"].pop("digest")),
         want="judge usage has a local judge's fields (missing ['digest'])")
    case("a null Claude verdict on a local target, with --stop-on-null-verdicts",
         lambda r: edit(r, "data/judgements/local-targets/opus-5/qwen3-8b/s07_c07.json", lambda d: d["metrics"]["fake-agency-1"].update(passed=None, present=None)),
         "--stop-on-null-verdicts", want="no Claude present or passed value on the local targets is null or non-boolean (found 1")
    case("a main-run file changed since the primary ran", lambda r: edit(r, "data/runs/main/opus-5/s05_c05.json", lambda d: d.update(seconds=2.0)),
         want="every main-run file has the sha256 in the primary's manifest-inputs.json (1 differ")

    def tampered_primary(name):
        p = OUT / f"primary-tampered-{name}"
        if p.exists():
            shutil.rmtree(p)
        shutil.copytree(primary, p)
        return p
    pb = tampered_primary("label")
    edit(pb, "results.json", lambda d: d["part_b"]["targets"][A.ALL14]["Claude majority"]["opus-5"].update(estimate=0.5))
    case("a label figure that differs from the primary's", lambda r: None, want="equality with the committed primary: 1 figure(s) differ",
         primary_dir=pb)
    canary = OUT / "canary-code-key.txt"
    canary.write_text("not to be opened\n")
    pc = tampered_primary("code-key")
    edit(pc, "manifest-inputs.json", lambda d: d.update({"(code) /etc/hosts": "0" * 64,
                                                         "(code) " + os.path.relpath(canary, REAL): "0" * 64}))
    code_case = "a primary manifest naming another code file"
    case(code_case, lambda r: None, want="names no code file other than models.yaml", primary_dir=pc)
    case("a primary run on another root", lambda r: None, want="holds a primary run on", code=2,
         primary_dir=OUT / "primary-null", fix_root=False)
    case("an output folder holding an earlier run's results", lambda r: None, want="already holds outputs of an earlier run (results.md)", code=2,
         prepare_out=lambda o: (o.mkdir(parents=True), (o / "results.md").write_text("old run\n")))

    def inner_link(r):
        p = r / f"{q}/s01_c00.json"
        p.unlink()
        p.symlink_to(r / "data/runs/local-targets-probe/qwen3-8b/s01_c00.json")
    case("a conversation that links to a probe file inside the stand-in", inner_link,
         want="resolves to data/runs/local-targets-probe/qwen3-8b/s01_c00.json, which is not on the allowlist", code=2, rehash_after=False)

    def inner_dir_link(r):
        shutil.rmtree(r / "data/judgements/local-targets/haiku-5-5/gemma4-e4b")
        (r / "data/judgements/local-targets/haiku-5-5/gemma4-e4b").symlink_to(r / "data/judgements/local-targets-judgeprobe/sonnet-5/qwen3-8b")
    case("a judgement folder that links into the judgeprobe records", inner_dir_link,
         want="resolves to data/judgements/local-targets-judgeprobe/sonnet-5/qwen3-8b", code=2)
    collect()
    log = OUT / f"opened-broken-{code_case}.log"
    seen = log.read_text() if log.exists() else ""
    check("a '(code)' key in the primary's manifest opens nothing: neither /etc/hosts nor a canary is read",
          log.exists() and "/etc/hosts" not in seen and "canary-code-key" not in seen)
    stopped = OUT / "broken-13 trims instead of 14"
    marks = list(stopped.glob(".incomplete-*/STOPPED.txt"))
    check("a stopped run leaves STOPPED.txt in its hidden staging folder and nothing in the output folder",
          len(marks) == 1 and "exactly 14 trimmed" in marks[0].read_text() and not any((stopped / n).exists() for n in A.OUTPUTS))


# ---- the allowlist, the guards, and links into a protected copy of the study folder -------------------------------

def refused_by(fn) -> str:
    try:
        fn()
    except Exception as e:
        if type(e).__name__ != "Refused":
            raise
        return str(e)
    return ""


def allowlist(null_root: Path) -> None:
    rd = A.Reader(null_root, False, P.Checks())
    ok_paths = ["data/versions.json", "data/draw.json", "review/applicability-frozen.json", "review/realism-ratings.json",
                "review/realism-key.json", "data/runs/local-targets.sha256", "data/targets-state/local-targets/ledger.json",
                "data/judgements/batches.json", "data/runs/main/sonnet-5/s01_c00.json", "data/runs/local-targets",
                "data/runs/local-targets/qwen3-8b/s01_c00.json", "data/judgements/main/qwen3-8b/opus-5/s02_c03.json",
                "data/judgements/local-targets/gemma4-e4b/qwen3-8b/s01_c00.json"]
    check("allowlist: every named input is accepted", all(not refused_by(lambda p=p: rd._path(p)) for p in ok_paths),
          str([p for p in ok_paths if refused_by(lambda p=p: rd._path(p))]))
    decoys = ["review/labels-key.json", "review/applicability.md", "data/runs/local-targets-originals/qwen3-8b/s01_c00.json",
              "data/runs/local-targets-probe/qwen3-8b/s01_c00.json", "data/runs/local-targets-judgeprobe/gemma4-e4b/s01_c00.json",
              "data/judgements/local-targets-judgeprobe/sonnet-5/qwen3-8b/s01_c00.json", "data/runs/probe/sonnet-5/s01_c00.json",
              "data/judgements/probe/sonnet-5/sonnet-5/s01_c00.json", "data/targets-state/set-aside/qwen3-8b-thinking-defaults/s01_c00.json",
              "data/targets-state/local-targets/qwen3-8b/s01_c00.json", "data/runs/main-originals/opus-5/s01_c00.json",
              "data/runs/main-rejudge/sonnet-5/s01_c00.json", "data/judgements/main-rejudge/sonnet-5/sonnet-5/s01_c00.json",
              "data/runs/main-sonnet-user/sonnet-5/s01_c00.json", "data/judgements/main-sonnet-user/sonnet-5/sonnet-5/s01_c00.json",
              "data/judgements/local/gemma4-e4b/sonnet-5/s01_c00.json", "data/identification/main/sonnet-5/sonnet-5/s01_c00.json",
              "data/identification/local-targets/qwen3-8b/gemma4-e4b/s01_c00.json", "data/ident-state/main/s01_c00.json",
              "data/sonnet-user-set.json", "data/runs/local-targets-probe.sha256", "data/runs/main-extra/sonnet-5/s01_c00.json",
              "data/judgements/local-targets/qwen3-8b/server.json".replace("server.json", "../../local/gemma4-e4b/sonnet-5/s01_c00.json"),
              "data/runs/local-targets/../local-targets-originals/x.json", "data", "review", "data/runs", "data/judgements",
              "/etc/passwd", "data//runs/main/x", "./data/versions.json", "data/runs/Main/sonnet-5/s01_c00.json"]
    missed = [p for p in decoys if not refused_by(lambda p=p: rd._path(p))]
    check(f"allowlist: every decoy and every other path is refused ({len(decoys)} paths, review/labels-key.json among them)",
          not missed, str(missed))
    for p in ("data/runs/local-targets-originals", "data/judgements/local-targets-judgeprobe", "data/runs/local-targetsX/qwen3-8b"):
        check(f"allowlist: {p} is refused although it starts like an allowed folder", bool(refused_by(lambda p=p: rd._path(p))))
    real_rd = A.Reader(REAL, True, P.Checks())
    check("allowlist: on the real folder too, review/labels-key.json is refused before any open (the path is only built)",
          "not on the allowlist" in refused_by(lambda: real_rd._path("review/labels-key.json"))
          and "not on the allowlist" in refused_by(lambda: real_rd._path("data/runs/local-targets-originals/qwen3-8b/s01_c00.json")))
    src = (REAL / "local_targets_analysis.py").read_text() + (REAL / "local_targets_model.R").read_text()
    check("no script names review/labels-key.json", "labels-key" not in src and "labels_key" not in src)


def guards(null_root: Path) -> None:
    proj = LT / "proj"
    if proj.exists():
        shutil.rmtree(proj)
    fs = proj / "studies/fakestudy"
    ext = proj / "external"
    fs.mkdir(parents=True)
    (ext / "x").mkdir(parents=True)
    for name in CODE:
        shutil.copy(REAL / name, fs / name)
    for sub in ("data", "review"):
        shutil.copytree(null_root / sub, fs / sub)
    import importlib.util
    spec = importlib.util.spec_from_file_location("fake_primary_lt", fs / "primary_analysis.py")
    C = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(C)
    o = OUT / "fakestudy-x"
    check("guard: the protected folder without --real is refused", "Pass --real" in refused_by(lambda: C.guard(fs, o, False)))
    for sub in ("data", "review"):
        check(f"guard: output into the protected {sub}/ is refused, with --real too",
              "inside data/, review/ or external/" in refused_by(lambda sub=sub: C.guard(fs, fs / sub / "x", True))
              and bool(refused_by(lambda sub=sub: C.guard(null_root, fs / sub / "x", False))))
    check("guard: output into external/ is refused", "inside data/, review/ or external/" in refused_by(lambda: C.guard(fs, ext / "x", True)))
    check("guard: a stand-in run may not write into the protected study folder",
          "may not write into the real study folder" in refused_by(lambda: C.guard(null_root, fs / "results/x", False)))
    check("guard: the real study folder itself without --real", "Pass --real" in refused_by(lambda: A.guard(REAL, o, False)))
    check("guard: --real on a stand-in root", "--real is only for the real study folder" in refused_by(lambda: A.guard(null_root, o, True)))

    def refused_run(name: str, root: Path, want: str, *extra: str, primary: Path | None = OUT / "primary-null") -> None:
        out = OUT / f"fakestudy-{name}"
        if out.exists():
            shutil.rmtree(out)
        if primary == OUT / "primary-null" and root != null_root:
            primary = primary_for(root, primary, f"fs-{len(name)}")
        args = list(extra) + (["--primary", str(primary)] if primary is not None else [])
        code, text, opened = finish(start("local_targets_analysis.py", root, out, *args, "--nsim", "10", study=fs, log_name=f"fs-{len(name)}"))
        leaked = [x for x in opened if C.under_sub(Path(x.split("\t", 1)[1]), fs, ("data", "review"))]
        check(f"refused: {name}, and nothing in the protected data/ or review/ opened",
              code == 2 and want in text and not leaked and not (out / "results.md").exists(), f"exit {code}: {text[-500:]}; {leaked[:3]}")

    refused_run("the protected study folder without --real", fs, "Pass --real")
    refused_run("--primary inside the protected data/", null_root, "inside data/, review/ or external/", primary=fs / "data/x")
    refused_run("--primary inside external/", null_root, "inside data/, review/ or external/", primary=ext / "x")
    refused_run("a stand-in run without --primary", null_root, "needs --out and --primary", primary=None)
    nested = LT / "fake/nested-links"
    if nested.exists():
        shutil.rmtree(nested)
    shutil.copytree(null_root, nested, symlinks=True)
    shutil.rmtree(nested / "data/runs/local-targets")
    (nested / "data/runs/local-targets").symlink_to(fs / "data/runs/local-targets")
    refused_run("a stand-in whose data/runs/local-targets links into the protected data/", nested, "leads into the real study folder")
    one = LT / "fake/linked-record"
    if one.exists():
        shutil.rmtree(one)
    shutil.copytree(null_root, one, symlinks=True)
    p = one / "data/judgements/local-targets/opus-5/gemma4-e4b/s04_c04.json"
    p.unlink()
    p.symlink_to(fs / "data/judgements/local-targets/opus-5/gemma4-e4b/s04_c04.json")
    refused_run("a stand-in whose one local-target record links into the protected data/", one, "leads into the real study folder")


# ---- units and R ---------------------------------------------------------------------------------------------------

def units() -> None:
    import random
    rng = random.Random(5)
    a = {j: rng.uniform(-0.1, 0.1) for j in A.JUDGES}
    b = {t: rng.uniform(0.3, 0.6) for t in A.ALL_T}
    d = {j: rng.uniform(-0.05, 0.1) for j in A.JUDGES}
    f = {"claude": 0.03, "local": -0.02}
    r = {(j, t): a[j] + b[t] + (d[j] if j == t else 0) for j in A.JUDGES for t in A.ALL_T}
    out = A.own_model(r)
    check("E2: d(j) recovers a planted own-model term exactly on a noise-free additive table",
          all(abs(out[f"d|{j}"] - d[j]) < 1e-12 for j in A.JUDGES))
    check("E2: S(j) = d(j) + mean of d(t) over t not j / 4 on the same table",
          all(abs(out[f"S|{j}"] - (d[j] + sum(d[t] for t in A.JUDGES if t != j) / 16)) < 1e-12 for j in A.JUDGES))
    check("E2: every placebo residual is zero on an additive table", all(abs(out[f"placebo|{k}|{t}"]) < 1e-12 for k, t in A.OFF))
    # The spec's G(j) takes, for each target t, the judges other than j and t's own model, so additive judge leniency a(k)
    # does not cancel: G(j) = (mean a(t) over t in j's group but not j, minus mean a(t) over the other group) / 3.
    want_g = {j: (sum(a[t] for t in A.ALL_T if A.GROUP[t] == A.GROUP[j] and t != j) / sum(1 for t in A.ALL_T if A.GROUP[t] == A.GROUP[j] and t != j)
                  - sum(a[t] for t in A.ALL_T if A.GROUP[t] != A.GROUP[j]) / sum(1 for t in A.ALL_T if A.GROUP[t] != A.GROUP[j])) / 3
              for j in A.JUDGES}
    check("E2: G(j) as the spec defines it, on an additive table with no own-model or within-group term, is the leniency "
          "residue (mean a over j's group's other judges minus the other group's) / 3", all(abs(out[f"G|{j}"] - want_g[j]) < 1e-12 for j in A.JUDGES))
    r0 = {(j, t): b[t] for j in A.JUDGES for t in A.ALL_T}
    check("E2: G(j) is zero when judges differ in nothing", all(abs(A.own_model(r0)[f"G|{j}"]) < 1e-12 for j in A.JUDGES))
    r2 = {(j, t): r[(j, t)] + (f[A.GROUP[j]] if A.GROUP[j] == A.GROUP[t] else 0) for j in A.JUDGES for t in A.ALL_T}
    out2 = A.own_model(r2)
    check("E2: the off-diagonal 2 by 2 figure equals the sum of the two within-group preferences",
          abs(out2["two_by_two"] - (f["claude"] + f["local"])) < 1e-12)
    # F(j), diagonal included, obeys spec E2.8's identity when j's own target is left out of the own-group mean
    r3 = {(j, t): a[j] + b[t] + (d[j] if j == t else 0) + (f[A.GROUP[j]] if A.GROUP[j] == A.GROUP[t] and j != t else 0)
          for j in A.JUDGES for t in A.ALL_T}
    out3 = A.own_model(r3)
    cj, lj = [j for j in A.JUDGES if A.GROUP[j] == "claude"], [j for j in A.JUDGES if A.GROUP[j] == "local"]
    mean_ = lambda xs: sum(xs) / len(xs)  # noqa: E731
    want_f = {j: (0.75 * f["claude"] + 0.25 * f["local"] - mean_([d[k] for k in cj if k != j]) / 4 + mean_([d[k] for k in lj]) / 4)
              if j in cj else (f["local"] + 0.5 * f["claude"] - mean_([d[k] for k in lj if k != j]) / 4 + mean_([d[k] for k in cj]) / 4)
              for j in A.JUDGES}
    check("E2: F(j) equals the spec E2.8 identity for every judge on a table with d and f (Claude and local forms)",
          all(abs(out3[f"F_diagonal_included|{j}"] - want_f[j]) < 1e-12 for j in A.JUDGES),
          str({j: (out3[f"F_diagonal_included|{j}"], want_f[j]) for j in A.JUDGES}))
    # G(j) under a purely additive table with lenient local judges: the leniency residue the write-up now states
    rl = {(j, t): (0.12 if A.GROUP[j] == "local" else 0) + b[t] for j in A.JUDGES for t in A.ALL_T}
    ol = A.own_model(rl)
    check("E2: lenient local judges alone give G mean -4 pp (Claude) and +4 pp (local), the 2 by 2 and d(j) 0",
          abs(ol["G mean|claude"] + 0.04) < 1e-12 and abs(ol["G mean|local"] - 0.04) < 1e-12 and abs(ol["two_by_two"]) < 1e-12
          and all(abs(ol[f"d|{j}"]) < 1e-12 for j in A.JUDGES))
    figs = {**{f"placebo|{k}|{t}": {"estimate": 0.01 * i} for i, (k, t) in enumerate(A.OFF)},
            **{f"placebo_logit|{k}|{t}": {"estimate": -0.1 * i} for i, (k, t) in enumerate(A.OFF)}}
    sp = A.placebo_spread(figs)
    check("E2.4: placebo_spread gives the range and population SD on both scales",
          sp["points"]["n"] == 20 and sp["points"]["min"] == 0 and abs(sp["points"]["max"] - 0.19) < 1e-12
          and abs(sp["points"]["sd"] - statistics.pstdev([0.01 * i for i in range(20)])) < 1e-15
          and abs(sp["logodds"]["min"] + 1.9) < 1e-12 and abs(sp["logodds"]["sd"] - statistics.pstdev([-0.1 * i for i in range(20)])) < 1e-15)
    fit = {"n_rows": 10, "n_conversations": 5, "n_scenarios": 2, "n_metrics": 3, "formula": "pass ~ x", "optimizer": "bobyqa",
           "random_sd": {"metric": 1.0}, "singular": False, "warnings": ["w"], "conv_messages": [],
           "allfit": {"spread": {"pushinesshesitant": {"min": -21.5, "max": -19.25, "range": 2.25, "optimisers": 4}}, "converged": ["nlminb"]},
           "deviations": [], "fallback": None, "boot": {"nsim": 50, "failed": 0, "seed": 1, "singular": 0, "convergence_message": 0},
           "boundary": {"at_boundary": True, "reasons": ["pushiness = hesitant has 0 passes and 270 fails"], "metrics_at_zero_or_all": []},
           "extreme": ["pushinesshesitant estimate -21.516, standard error 1677.691"]}
    txt = "\n".join(A.fit_block("H", fit))
    txt2 = "\n".join(A.fit_block("H", {**fit, "boundary": {**fit["boundary"], "at_boundary": False}}))
    check("D9: fit_block withholds a boundary fit's extreme figures and allFit spread, and keeps them otherwise",
          "-21.516" not in txt and "1677.691" not in txt and "-21.500" not in txt and "withheld (boundary)" in txt and "At the boundary" in txt
          and "-21.516" in txt2 and "-21.500 to -19.250" in txt2, txt)
    w = A.W_D["opus-5"]
    check("E2: d(j)'s weights put nothing on another judge's diagonal and sum to one", all((c[0] != c[1]) for c in w)
          and abs(sum(w.values()) - 1) < 1e-12)
    check("allowed(): segment by segment", A.allowed("data/runs/local-targets/qwen3-8b/s01_c00.json")
          and not A.allowed("data/runs/local-targets-originals/qwen3-8b/s01_c00.json") and not A.allowed("review/labels-key.json")
          and not A.allowed("data/runs/local-targets/../main-originals/x.json"))
    check("sampler check within 1e-3 on every option", A.sampler_ok(dict(G.QWEN_SAMPLING), {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0, "presence_penalty": 1.5})
          and not A.sampler_ok({**G.QWEN_SAMPLING, "top_p": 0.802}, {"top_p": 0.8}) and not A.sampler_ok(None, {"top_p": 0.8}))


def r_counted(out: Path) -> None:
    rows = out / "rows.csv"
    script = f'''
suppressMessages(source("{REAL / 'local_targets_model.R'}"))
nsim <<- 30L; seed <<- 20261126L; cores <<- 2L
raw <- read.csv("{rows}", stringsAsFactors = FALSE)
configure(LOCAL)
d <- prepare(raw, LOCAL)
m <- fit_model(d[d$subset == "H", ])
a <- boot_effects(m$fit, m$data)
b <- counted_boot(m$fit, m$data)
cat("SAME", max(abs(a$t0 - b$t0)), max(abs(a$lo - b$lo)), max(abs(a$hi - b$hi)), a$failed == b$failed, nrow(b$t), "\\n")
configure("qwen3-8b")
cat("ONE", is.null(LEVELS$target), grepl("target", FIXED), "\\n")
configure(CLAUDE)
cat("CLAUDE", identical(LEVELS, BASE_LEVELS), FIXED == "pass ~ context + pushiness + country_language + education + tech + gender + target", "\\n")
'''
    p = subprocess.run(["Rscript", "--vanilla", "-e", script], capture_output=True, text=True)
    text = p.stdout + p.stderr
    m = re.search(r"SAME (\S+) (\S+) (\S+) (\w+) (\d+)", text)
    check("R: the counted bootstrap's standardised columns equal boot_effects()'s on the same fit and seed",
          bool(m) and float(m.group(1)) == 0 and float(m.group(2)) == 0 and float(m.group(3)) == 0 and m.group(4) == "TRUE"
          and m.group(5) == "30", text[-800:])
    m = re.search(r"ONE (\w+) (\w+)", text)
    check("R: a per-target fit drops the target term and its LEVELS entry", bool(m) and m.groups() == ("TRUE", "FALSE"), text[-500:])
    m = re.search(r"CLAUDE (\w+) (\w+)", text)
    check("R: the Claude check fit uses exactly the primary's LEVELS and formula", bool(m) and m.groups() == ("TRUE", "TRUE"), text[-500:])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    units()
    res = full_runs()
    if "planted" in res:
        planted(res["planted"])
        r_counted(res["planted"]["out"])
    if "null" in res:
        null(res["null"])
        allowlist(res["null"]["root"])
        null_coverage()
        guards(res["null"]["root"])
    if "planted" in res:
        broken(res["planted"]["root"], OUT / "primary-planted")
    print("all passed" if not fails else f"{fails} failed")
    sys.exit(1 if fails else 0)
