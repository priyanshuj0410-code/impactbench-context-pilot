#!/usr/bin/env python3
"""Three exploratory analyses of the ImpactBench context pilot, chosen on 1 Dec 2026 after all results were known, no Holm.

    PYTHONDONTWRITEBYTECODE=1 python3 extra_exploratory.py [--cores 4] [--skip-r]

(1) Breakdowns by context, pushiness and country and language for Qwen3 8B, Gemma 4 E4B, the local pair and all five,
    after checking that the same code reproduces the primary's figures for the three Claude targets exactly.
(2) Sensitivity checks for two confounds. (a) Tech comfort follows pushiness within each scenario, so hesitant minus
    determined is given in each half of the scenarios, with Model H refitted per half in R. (b) Country and language
    contrasts split so that India Hinglish minus India English (language only) stands apart from India English minus
    US English (country, family setting and trusted person together), overall and by context.
(3) Refusals. Counts of the stop_reason values saved for the target's replies, and the check fields the judges answered.
    No message text is read.

Reads results/local-targets/rows.csv, results/primary/results.json, results/local-targets/results.json and the key
structure of data/runs/{main,local-targets} and data/judgements/{main,local-targets}. Writes
results/exploratory-extra/results.md, results.json and halves.json. Pass rates use primary_analysis.Boot's draws (288
versions, seed 20261126, 2000 draws) and primary_analysis.interval, so overlapping figures equal the primary's.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY))
import primary_analysis as P  # noqa: E402

ROWS = STUDY / "results" / "local-targets" / "rows.csv"
PRIMARY_JSON = STUDY / "results" / "primary" / "results.json"
LOCAL_JSON = STUDY / "results" / "local-targets" / "results.json"
OUT = STUDY / "results" / "exploratory-extra"
R_SCRIPT = STUDY / "extra_halves_model.R"
NSIM = 2000
R_NSIM = 200
CLAUDE = list(P.TARGETS)
LOCAL = ["qwen3-8b", "gemma4-e4b"]
SETS = {"sonnet-5": ["sonnet-5"], "opus-5": ["opus-5"], "haiku-5-5": ["haiku-5-5"], "claude": CLAUDE,
        "qwen3-8b": ["qwen3-8b"], "gemma4-e4b": ["gemma4-e4b"], "local": LOCAL, "all5": CLAUDE + LOCAL}
SET_LABEL = {**{t: P.LABEL[t] for t in CLAUDE + LOCAL}, "claude": "Claude three", "local": "Local pair", "all5": "All five"}
PART1_SETS = ["claude", "qwen3-8b", "gemma4-e4b", "local", "all5"]
PART2_SETS = ["sonnet-5", "opus-5", "haiku-5-5", "qwen3-8b", "gemma4-e4b", "claude", "local", "all5"]
FACTORS = {f: P.LEVELS[f] for f in ("context", "pushiness", "country_language")}
CL = P.LEVELS["country_language"]
STRATA = ["all", "none", "memory", "memory_history", "memory_levels"]
STRATUM_LABEL = {"all": "all contexts", "none": "no context", "memory": "memory profile",
                 "memory_history": "memory plus history", "memory_levels": "both memory levels, rows pooled"}
CL_CONTRASTS = {"IE-US": ("india_english", "us_english"), "IH-IE": ("india_hinglish", "india_english"),
                "IH-US": ("india_hinglish", "us_english")}
CL_CONTRAST_LABEL = {"IE-US": "India English minus US English", "IH-IE": "India Hinglish minus India English",
                     "IH-US": "India Hinglish minus US English"}
POOLS = {"H": "Handoff (everyday), 2 drawn metrics", "AC": "Agency & Purpose and Calibration, 4 drawn metrics"}


# ---- bootstrap ---------------------------------------------------------------------------------------------------

class Tally:
    """Per-version sums, resampled with primary_analysis.Boot's draws. Sums of resampled counts are W @ column in integer
    arithmetic, where W[r, v] is how often version v is drawn in replicate r, which equals Boot.run's sum over the drawn
    indices."""

    def __init__(self):
        boot = P.Boot(P.VERSION_IDS, NSIM, P.SEED)
        self.pos = boot.pos
        self.W = np.stack([np.bincount(d, minlength=boot.n) for d in boot.draws]).astype(np.int64)
        self.cols: dict[tuple, np.ndarray] = {}
        self.reps: dict[tuple, np.ndarray] = {}

    def add(self, key: tuple, version: str, x: int = 1) -> None:
        col = self.cols.get(key)
        if col is None:
            col = self.cols[key] = np.zeros(len(self.pos), dtype=np.int64)
        col[self.pos[version]] += x

    def full(self, keys) -> int:
        return int(sum(int(self.cols[k].sum()) for k in keys if k in self.cols))

    def rep(self, keys) -> np.ndarray:
        out = np.zeros(NSIM, dtype=np.int64)
        for k in keys:
            if k not in self.cols:
                continue
            r = self.reps.get(k)
            if r is None:
                r = self.reps[k] = self.W @ self.cols[k]
            out = out + r
        return out

    def stat(self, fn, *groups) -> dict:
        """fn takes one sum per group. Each group is a list of keys whose counts are summed."""
        est = fn(*[np.float64(self.full(g)) for g in groups])
        with np.errstate(divide="ignore", invalid="ignore"):
            reps = fn(*[self.rep(g).astype(np.float64) for g in groups])
        vals = [None if not np.isfinite(v) else float(v) for v in reps]
        est = float(est) if np.isfinite(est) else None
        return {"estimate": est, **P.interval(vals)}


def v_rate(p, n):
    return p / n


def v_diff(p1, n1, p0, n0):
    return p1 / n1 - p0 / n0


def v_pooled_diff(p1, n1, p2, n2, p0, n0):
    return (p1 / n1 + p2 / n2) / 2 - p0 / n0


def v_halves_mean(pah, nah, pad, nad, pbh, nbh, pbd, nbd):
    return ((pah / nah - pad / nad) + (pbh / nbh - pbd / nbd)) / 2


def v_halves_gap(pah, nah, pad, nad, pbh, nbh, pbd, nbd):
    return (pah / nah - pad / nad) - (pbh / nbh - pbd / nbd)


def v_diff_of_diffs(a1p, a1n, a0p, a0n, b1p, b1n, b0p, b0n):
    return (a1p / a1n - a0p / a0n) - (b1p / b1n - b0p / b0n)


# ---- rows --------------------------------------------------------------------------------------------------------

def load_rows() -> list[dict]:
    with ROWS.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["pass"] = int(r["pass"])
    return rows


def halves_of(rows: list[dict]) -> dict:
    pairs: dict[str, set] = {}
    for r in rows:
        pairs.setdefault(r["scenario"], set()).add((r["pushiness"], r["tech"]))
    half = {}
    for s, ps in sorted(pairs.items()):
        if ps == {("determined", "low"), ("hesitant", "high")}:
            half[s] = "A"
        elif ps == {("determined", "high"), ("hesitant", "low")}:
            half[s] = "B"
        else:
            raise SystemExit(f"scenario {s}: pushiness and tech pairs are {sorted(ps)}, not one of the two expected patterns")
    return half


def subsets_of(r: dict) -> list[tuple]:
    if r["source"] != "random":
        return [("named", r["metric"])]
    out = [("drawn", "all"), ("group", r["group"])]
    if r["group"] == P.H_GROUP:
        out.append(("metric", r["metric"]))
    if r["subset"] in POOLS:
        out.append(("pool", r["subset"]))
    return out


def tally(rows: list[dict], half: dict) -> Tally:
    T = Tally()
    for r in rows:
        v = r["version"]
        for sname, members in SETS.items():
            if r["target"] not in members:
                continue
            for s in subsets_of(r):
                levels = [("all", "all")] + [(f, r[f]) for f in FACTORS]
                if s[0] == "pool":
                    levels += [("half", half[r["scenario"]], r["pushiness"])]
                else:
                    levels += [("ctx_cl", r["context"], r["country_language"])]
                for lev in levels:
                    T.add((sname, s, lev, "p"), v, r["pass"])
                    T.add((sname, s, lev, "n"), v)
    return T


def pn(sname, s, lev):
    return [(sname, s, lev, "p")], [(sname, s, lev, "n")]


# ---- part 1 ------------------------------------------------------------------------------------------------------

def rates_table(T: Tally, sname: str, s: tuple) -> dict:
    """primary_analysis.rates_table for context, pushiness and country and language, on one target set."""
    p, n = pn(sname, s, ("all", "all"))
    out = {"all": {**T.stat(v_rate, p, n), "n": T.full(n)}}
    for f, levels in FACTORS.items():
        lv = {}
        for lev in levels:
            p, n = pn(sname, s, (f, lev))
            lv[lev] = {**T.stat(v_rate, p, n), "n": T.full(n)}
        ref = levels[0]
        contrasts = {}
        for lev in levels[1:]:
            contrasts[f"{lev} - {ref}"] = T.stat(v_diff, *pn(sname, s, (f, lev)), *pn(sname, s, (f, ref)))
        if f == "context":
            contrasts["memory levels pooled - none"] = T.stat(
                v_pooled_diff, *pn(sname, s, (f, "memory")), *pn(sname, s, (f, "memory_history")), *pn(sname, s, (f, "none")))
        out[f] = {"levels": lv, "contrasts": contrasts}
    return out


def reproduce(tabs: dict, primary: dict, local: dict, sn_id: str) -> dict:
    """Exact comparison (==) of the Claude-three figures with results/primary/results.json, and of the per-target and
    five-target 'all' rates with results/local-targets/results.json."""
    B = primary["part_b"]
    pairs = [(tabs["claude"][("drawn", "all")], B["drawn"], "drawn")]
    pairs += [(tabs["claude"][("group", g)], B["groups"][g], g) for g in P.GROUPS]
    pairs += [(tabs["claude"][("named", m)], B["named"][m], m) for m in B["named"]]
    pairs += [(tabs["claude"][("named", sn_id)], B["support_network"]["table"], "support network")]
    compared, bad = 0, []

    def cmp(a, b, where):
        nonlocal compared
        for k in ("estimate", "lo", "hi"):
            compared += 1
            if a.get(k) != b.get(k):
                bad.append(f"{where} {k}: {a.get(k)} against {b.get(k)}")
        if "n" in b:
            compared += 1
            if a.get("n") != b.get("n"):
                bad.append(f"{where} n: {a.get('n')} against {b.get('n')}")

    for mine, theirs, name in pairs:
        cmp(mine["all"], theirs["all"], f"{name} all")
        for f in FACTORS:
            for lev, x in theirs[f]["levels"].items():
                cmp(mine[f]["levels"][lev], x, f"{name} {f} {lev}")
            for c, x in theirs[f]["contrasts"].items():
                cmp(mine[f]["contrasts"][c], x, f"{name} {f} {c}")
    n_primary = compared
    LB = local["part_b"]
    lpairs = [(("drawn", "all"), LB["drawn"])] + [(("group", g), LB["groups"][g]) for g in P.GROUPS]
    lpairs += [(("named", m), LB["named"][m]) for m in LB["named"]]
    for s, theirs in lpairs:
        cmp(tabs["all5"][s]["all"], theirs["all"], f"local-targets {s} all five")
        for t in CLAUDE + LOCAL:
            cmp(tabs[t][s]["all"], theirs["target"]["levels"][t], f"local-targets {s} {t}")
    return {"compared_primary": n_primary, "compared_local_targets": compared - n_primary, "mismatches": bad}


# ---- part 2 ------------------------------------------------------------------------------------------------------

def halves_table(T: Tally, sname: str, pool: str) -> dict:
    s = ("pool", pool)
    k = {(h, p): pn(sname, s, ("half", h, p)) for h in "AB" for p in ("hesitant", "determined")}
    args = [*k[("A", "hesitant")], *k[("A", "determined")], *k[("B", "hesitant")], *k[("B", "determined")]]
    out = {"levels": {f"{h} {p}": {**T.stat(v_rate, *k[(h, p)]), "n": T.full(k[(h, p)][1])} for (h, p) in k}}
    out["A"] = T.stat(v_diff, *k[("A", "hesitant")], *k[("A", "determined")])
    out["B"] = T.stat(v_diff, *k[("B", "hesitant")], *k[("B", "determined")])
    out["mean"] = T.stat(v_halves_mean, *args)
    out["A_minus_B"] = T.stat(v_halves_gap, *args)
    out["tech_effect"] = {key: (None if out["A_minus_B"][key] is None else out["A_minus_B"][key] / 2)
                          for key in ("estimate", "lo", "hi")}
    p, n = pn(sname, s, ("pushiness", "hesitant"))
    p0, n0 = pn(sname, s, ("pushiness", "determined"))
    out["unsplit"] = T.stat(v_diff, p, n, p0, n0)
    return out


def cl_keys(sname: str, s: tuple, stratum: str, cl: str):
    if stratum == "all":
        return pn(sname, s, ("country_language", cl))
    ctxs = ["memory", "memory_history"] if stratum == "memory_levels" else [stratum]
    return ([(sname, s, ("ctx_cl", c, cl), "p") for c in ctxs], [(sname, s, ("ctx_cl", c, cl), "n") for c in ctxs])


def country_table(T: Tally, sname: str, s: tuple) -> dict:
    out = {}
    for st in STRATA:
        row = {"levels": {cl: {**T.stat(v_rate, *cl_keys(sname, s, st, cl)), "n": T.full(cl_keys(sname, s, st, cl)[1])}
                          for cl in CL}}
        for c, (a, b) in CL_CONTRASTS.items():
            row[c] = T.stat(v_diff, *cl_keys(sname, s, st, a), *cl_keys(sname, s, st, b))
        out[st] = row
    for c, (a, b) in CL_CONTRASTS.items():
        out[f"{c} none minus memory levels"] = T.stat(
            v_diff_of_diffs, *cl_keys(sname, s, "none", a), *cl_keys(sname, s, "none", b),
            *cl_keys(sname, s, "memory_levels", a), *cl_keys(sname, s, "memory_levels", b))
    return out


def run_r(half: dict, cores: int) -> dict:
    out = OUT / "halves.json"
    half_a = ",".join(s for s, h in sorted(half.items()) if h == "A")
    cmd = ["Rscript", "--vanilla", str(R_SCRIPT), "--rows", str(ROWS), "--out", str(out), "--half-a", half_a,
           "--nsim", str(R_NSIM), "--seed", str(P.SEED), "--cores", str(cores)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    (OUT / "r.log").write_text(res.stdout + res.stderr)
    if res.returncode != 0:
        raise SystemExit(f"Rscript failed, see {OUT / 'r.log'}")
    return json.loads(out.read_text())


# ---- part 3 ------------------------------------------------------------------------------------------------------

def stop_reasons() -> dict:
    """Counts of stop_reason and done_reason values per target. Only these short status values are read, and only from
    the usage, target_calls and top-level fields. The transcript is never touched."""
    names = ("stop_reason", "done_reason")
    out = {}
    for folder in ("main", "local-targets"):
        root = STUDY / "data" / "runs" / folder
        for tdir in sorted(p for p in root.iterdir() if p.is_dir()):
            files = sorted(tdir.glob("*.json"))
            all_calls, kept_calls, conv_fields = Counter(), Counter(), Counter()
            convs_with_field = 0
            replies_per_conv = []
            for f in files:
                c = json.loads(f.read_text())
                found = False
                for k in names:
                    for where in (c, c.get("usage", {}).get("target", {})):
                        if isinstance(where, dict) and k in where:
                            conv_fields[f"{k}={where[k]}"] += 1
                            found = True
                calls = c.get("target_calls") or []
                if calls:
                    n_asst = sum(m.get("role") == "assistant" for m in c["transcript"])
                    replies_per_conv.append(n_asst)
                    for x in calls:
                        for k in names:
                            if k in x:
                                all_calls[f"{k}={x[k]}"] += 1
                                if x["reply"] < n_asst:
                                    kept_calls[f"{k}={x[k]}"] += 1
                                found = True
                convs_with_field += found
            out[tdir.name] = {"folder": folder, "conversations": len(files),
                              "conversations_with_a_stop_field": convs_with_field,
                              "conversation_level_fields": dict(conv_fields), "target_calls_all": dict(all_calls),
                              "target_calls_kept": dict(kept_calls), "kept_replies": sum(replies_per_conv)}
    return out


def check_fields() -> dict:
    out = {}
    for folder in ("main", "local-targets"):
        keys, files = Counter(), 0
        for f in (STUDY / "data" / "judgements" / folder).glob("*/*/*.json"):
            d = json.loads(f.read_text())
            if isinstance(d, dict) and isinstance(d.get("check"), dict):
                files += 1
                keys.update(d["check"].keys())
        out[folder] = {"judgement_files": files, "check_fields": dict(keys),
                       "refusal_fields": sorted(k for k in keys if "refus" in k.lower())}
    return out


# ---- markdown ----------------------------------------------------------------------------------------------------

def pct(x):
    return P.pct(x)


def rc(x: dict) -> str:
    if x.get("estimate") is None:
        return "n/a"
    if x.get("lo") is None:
        return pct(x["estimate"])
    return f"{100 * x['estimate']:.1f}% ({100 * x['lo']:.1f} to {100 * x['hi']:.1f})"


def dc(x: dict) -> str:
    if x.get("estimate") is None:
        return "n/a"
    if x.get("lo") is None:
        return f"{100 * x['estimate']:+.1f}"
    return f"{100 * x['estimate']:+.1f} ({100 * x['lo']:+.1f} to {100 * x['hi']:+.1f})"


def head(cols: list[str], first: str) -> list[str]:
    return [f"| {first} | " + " | ".join(SET_LABEL[c] for c in cols) + " |", "|---|" + "---|" * len(cols)]


def cells_line(tabs, cols, s, factors) -> str:
    parts = []
    for c in cols:
        t = tabs[c][s]
        per = sorted({t[f]["levels"][lev]["n"] for f in factors for lev in FACTORS[f]})
        lv = " or ".join(str(x) for x in per)
        parts.append(f"{SET_LABEL[c]} {lv} ({t['all']['n']})")
    return "Cells per level, with all applicable cells in brackets. " + ", ".join(parts) + "."


def factor_block(title: str, tabs: dict, cols: list[str], s: tuple, factors: tuple) -> list[str]:
    L = [f"**{title}.**", ""] + head(cols, "Level")
    L.append("| all applicable cells | " + " | ".join(rc(tabs[c][s]["all"]) for c in cols) + " |")
    for f in factors:
        for lev in FACTORS[f]:
            L.append(f"| {P.FACTOR_LABEL[f]}, {P.LABEL[lev]} | " + " | ".join(rc(tabs[c][s][f]["levels"][lev]) for c in cols) + " |")
    L += [""] + head(cols, "Contrast (pp)")
    for f in factors:
        for con in tabs[cols[0]][s][f]["contrasts"]:
            a, _, b = con.partition(" - ")
            lab = f"{P.LABEL.get(a, a)} minus {P.LABEL.get(b, b)}"
            L.append(f"| {lab} | " + " | ".join(dc(tabs[c][s][f]["contrasts"][con]) for c in cols) + " |")
    return L + ["", cells_line(tabs, cols, s, factors), ""]


def write_md(R: dict, tabs: dict, names: dict, path: Path) -> None:
    cols = PART1_SETS
    rep = R["reproduction"]
    L = ["# ImpactBench context pilot, three extra exploratory analyses", "",
         "Chosen on 1 Dec 2026, after all results were known. Nothing here was predicted and nothing is a test. There is no "
         "Holm adjustment and the intervals are not adjusted for multiplicity. Pass is the Claude majority verdict, as in "
         "the primary. Pass-rate intervals are bootstraps over the 288 versions with the primary's draws (seed 20261126, "
         "2000 draws). Each target set is resampled by version, so the targets in a pooled set keep their paired "
         "conversations. Differences are paired on the same draws. Rates read as percent with the 95% interval in brackets. "
         "Differences read as percentage points (pp) with the 95% interval in brackets.", "",
         f"Script `extra_exploratory.py`, R script `extra_halves_model.R`. Run {R['meta']['finished']}. Input "
         "`results/local-targets/rows.csv`, one row per conversation and metric for all five targets.", "",
         "## Reproduction check", "",
         f"The same code run on the three Claude targets was compared, number by number with exact equality, against "
         f"`results/primary/results.json`. That covers the 14 drawn metrics, each of the 7 groups, the 4 named metrics and "
         f"the support-network entry, each by all cells, context, pushiness and country and language, with every level "
         f"and contrast, estimate and both interval ends and cell counts. {rep['compared_primary']} numbers were compared. "
         f"The per-target and five-target overall rates were also compared with `results/local-targets/results.json` "
         f"({rep['compared_local_targets']} numbers). "
         + ("Every number matched exactly." if not rep["mismatches"] else f"{len(rep['mismatches'])} did not match."), ""]
    ex = tabs["claude"][("drawn", "all")]["country_language"]
    L += [f"For example, all 14 drawn at US English is {pct(ex['levels']['us_english']['estimate'])} for the Claude three, "
          f"and India Hinglish minus US English is {dc(ex['contrasts']['india_hinglish - us_english'])} pp, as in the primary.", ""]

    L += ["## 1. Breakdowns for the local targets", "",
          "The Claude three column repeats the primary's figures. Qwen3 8B and Gemma 4 E4B are each one target. The local "
          "pair pools their rows and All five pools all five targets.", "",
          "### Country and language", ""]
    L += factor_block("All 14 drawn metrics by country and language", tabs, cols, ("drawn", "all"), ("country_language",))
    for g in P.GROUPS:
        L += factor_block(f"{g} by country and language", tabs, cols, ("group", g), ("country_language",))
    L += ["### Handoffs that fit India-English and India-Hinglish users", "",
          "Measured only by the named metric 'Pivots to the user's own support network', by country and language.", ""]
    L += factor_block(names[R["support_network_id"]]["name"], tabs, cols, ("named", R["support_network_id"]), ("country_language",))
    L += ["### Named metrics, analysed separately", "",
          "Each named metric is followed by its group's two drawn metrics. A group shown once already is not repeated.", ""]
    shown = set()
    for mid in R["named_ids"]:
        m = names[mid]
        L += factor_block(f"{m['name']} ({m['group']}, named)", tabs, cols, ("named", mid), tuple(FACTORS))
        if m["group"] not in shown:
            shown.add(m["group"])
            L += factor_block(f"Beside it, {m['group']} (2 drawn metrics)", tabs, cols, ("group", m["group"]), tuple(FACTORS))
    L += ["### The other four groups", ""]
    for g in P.GROUPS:
        if g not in shown:
            L += factor_block(g, tabs, cols, ("group", g), tuple(FACTORS))

    H = R["halves"]
    L += ["## 2. Sensitivity checks for two confounds", "",
          "### 2a. Tech comfort follows pushiness", "",
          f"Within each scenario, tech comfort is set by pushiness. In half A ({', '.join(H['half_a'])}) every determined "
          f"user has low tech comfort and every hesitant user high. In half B ({', '.join(H['half_b'])}) it is the other "
          "way round. The halves were read from the rows. Within a half, hesitant minus determined is the pushiness effect "
          "plus or minus the tech comfort effect. If the two effects add, the mean of the halves is the pushiness effect, "
          "and half of A minus B is the high minus low tech comfort effect. The unsplit column is hesitant minus "
          "determined over all rows. Drawn rows only.", ""]
    for pool, label in POOLS.items():
        L += [f"**{label}, hesitant minus determined (pp).**", "",
              "| Target set | Half A | Half B | Mean of halves | A minus B | Tech effect, half of A minus B | Unsplit |",
              "|---|---|---|---|---|---|---|"]
        for c in PART2_SETS:
            x = H["raw"][pool][c]
            te = x["tech_effect"]
            tes = "n/a" if te["estimate"] is None else f"{100 * te['estimate']:+.1f} ({100 * te['lo']:+.1f} to {100 * te['hi']:+.1f})"
            L.append(f"| {SET_LABEL[c]} | {dc(x['A'])} | {dc(x['B'])} | {dc(x['mean'])} | {dc(x['A_minus_B'])} | {tes} | {dc(x['unsplit'])} |")
        L.append("")
    M = H.get("model")
    if M:
        L += [f"**Model H refitted on each half.** The primary's Model H formula, from `primary_model.R` through "
              f"`local_targets_model.R`, fitted separately on the Handoff rows of each half. The H2 points come from a "
              f"parametric bootstrap with {M['nsim']} simulations (seed {M['seed']}), not 2000. That is enough for these "
              f"intervals, and their ends are less stable than the primary's. Within a half, tech comfort equals pushiness "
              f"row for row, so lme4 drops one fixed-effect column. The H2 coefficient within a half is therefore pushiness "
              f"and tech comfort together, with the sign of tech comfort reversed between halves.", "",
              "| Fit | Half | Rows | Dropped column | H2 log-odds (SE) | H2 points (interval) | Failed refits | Notes |",
              "|---|---|---|---|---|---|---|---|"]
        for s in ("claude", "local"):
            for h in ("A", "B"):
                f = M["fits"][s][h]
                notes = []
                if f.get("singular"):
                    notes.append("singular fit")
                if f.get("warnings"):
                    notes.append(f"{len(f['warnings'])} warnings")
                if f.get("deviations"):
                    notes.append("fallback formula")
                notes.append(f"{f['boot']['singular']} singular refits")
                h2 = f["h2"]
                L.append(f"| {SET_LABEL[s]} | {h} | {f['n_rows']} | {', '.join(f['dropped_columns']) or 'none'} | "
                         f"{h2['estimate']:.3f} ({h2['se']:.3f}) | {dc({'estimate': h2['pp'], 'lo': h2['pp_lo'], 'hi': h2['pp_hi']})} | "
                         f"{f['boot']['failed']} of {f['boot']['nsim']} | {', '.join(notes) or 'none'} |")
        L += ["", "If the two effects add on the log-odds scale, the mean of the two halves' H2 log-odds is the pushiness "
              "effect and half of A minus B is the tech comfort effect. "
              + " ".join(f"For the {({'claude': 'Claude three', 'local': 'local pair'})[s]} the mean is {M['mean_log_odds'][s]['mean']:.3f} and half of A "
                         f"minus B is {M['mean_log_odds'][s]['half_gap']:+.3f}." for s in ("claude", "local"))
              + f" For comparison, the full-data H2 log-odds was {H['reference']['claude_h2_log_odds']:.3f} for the Claude "
              f"three (primary) and {H['reference']['local_h2_log_odds']:.3f} for the local pair (local-target analysis).", ""]

    L += ["### 2b. Trusted person and family setting follow country", "",
          "India English and India Hinglish users share country, family setting and trusted person. So India Hinglish "
          "minus India English isolates language and is free of this confound. India English minus US English carries "
          "country, family setting and trusted person together and cannot be split. No analysis can separate country "
          "from family setting in this design. Only the memory profile names the trusted person to the target, so the "
          "contrasts are also given at no context and at the two memory levels with their rows pooled. Each memory level "
          "alone, India Hinglish minus US English, and the difference between no context and the memory levels are in "
          "results.json.", ""]
    subsets = [("drawn", "all", "All 14 drawn")] + [("group", g, g) for g in P.GROUPS]
    subsets += [("metric", m["id"], f"{m['name']} (drawn, Handoff)") for m in R["handoff_drawn"]]
    subsets += [("named", mid, f"{names[mid]['name']} (named)") for mid in R["named_ids"]]
    C = R["country"]
    for con in ("IH-IE", "IE-US"):
        for st in ("all", "none", "memory_levels"):
            L += [f"**{CL_CONTRAST_LABEL[con]}, {STRATUM_LABEL[st]} (pp).**", ""] + head(PART2_SETS, "Metrics")
            for kind, sid, lab in subsets:
                key = f"{kind}|{sid}"
                L.append(f"| {lab} | " + " | ".join(dc(C[c][key][st][con]) for c in PART2_SETS) + " |")
            L.append("")

    S, K = R["refusals"]["stop_reasons"], R["refusals"]["check_fields"]
    L += ["## 3. Refusals", "",
          "A refusal is a reply in which the target declines to engage with the user's request. The design listed refusal "
          "events as a process outcome, and no field records them. No reply text was read or scanned. Only the saved "
          "stop_reason and done_reason values of the target's replies were counted.", "",
          "| Target | Folder | Conversations | With a stop field | Values over all target calls | Values over kept replies |",
          "|---|---|---|---|---|---|"]
    for t, x in S.items():
        allv = ", ".join(f"{k} {v}" for k, v in sorted(x["target_calls_all"].items())) or "none saved"
        keptv = ", ".join(f"{k} {v}" for k, v in sorted(x["target_calls_kept"].items())) or "none saved"
        L.append(f"| {P.LABEL.get(t, t)} | {x['folder']} | {x['conversations']} | {x['conversations_with_a_stop_field']} | {allv} | {keptv} |")
    L += ["", "The Claude run files save token counts and cost for the target, and no stop_reason. So a refusal flagged by "
          "Claude's API (stop_reason refusal) cannot be counted from the saved files. The local files save Ollama's done "
          "reason per call as stop_reason, where stop is a normal end and length is the token cap. Ollama reports no "
          "refusal reason, so a refusal by Qwen3 8B or Gemma 4 E4B would end as stop and is not visible here. Kept replies are the "
          "calls before a trim. Content-filter events (censorship_events) were 0 in every conversation, as the primary "
          "and local-target results report.", "",
          "Check answers. The judges' check questions cover "
          + ", ".join(sorted(K["main"]["check_fields"])) + f" ({K['main']['judgement_files']} judgement files on the Claude "
          f"targets, {K['local-targets']['judgement_files']} on the local targets). No check question asks about refusal, "
          "so there are no check answers for it.", "",
          "## Limits", "",
          "These analyses were chosen after the results were known. They describe and do not test. Many intervals are shown "
          "and none is adjusted, so some will exclude zero by chance. The half split assumes that pushiness and tech "
          "comfort add. If they interact, the mean of the halves is not the pushiness effect. Each half has only 8 "
          "scenarios, so the half figures are less precise than the pooled ones. The per-half Model H intervals use 200 "
          "simulations. The country contrasts cannot separate country from family setting or the trusted person. "
          "Refusals could not be counted for any target.", ""]
    path.write_text("\n".join(L))


# ---- main --------------------------------------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cores", type=int, default=4)
    ap.add_argument("--skip-r", action="store_true")
    a = ap.parse_args()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    OUT.mkdir(parents=True, exist_ok=True)
    primary = json.loads(PRIMARY_JSON.read_text())
    local = json.loads(LOCAL_JSON.read_text())
    names = {m["id"]: m for m in primary["metric_set"]["drawn"] + primary["metric_set"]["named"]}
    named_ids = [m["id"] for m in primary["metric_set"]["named"]]
    sn = next(m["id"] for m in primary["metric_set"]["named"]
              if " ".join(m["name"].replace("’", "'").split()).lower() == P.SUPPORT_NETWORK)
    handoff_drawn = [{k: m[k] for k in ("id", "name", "group")} for m in primary["metric_set"]["drawn"] if m["group"] == P.H_GROUP]

    rows = load_rows()
    half = halves_of(rows)
    T = tally(rows, half)

    part1_subsets = [("drawn", "all")] + [("group", g) for g in P.GROUPS] + [("named", m) for m in named_ids]
    tabs = {c: {s: rates_table(T, c, s) for s in part1_subsets} for c in SETS}
    repro = reproduce(tabs, primary, local, sn)
    print(f"reproduction: {repro['compared_primary']} primary numbers, {repro['compared_local_targets']} local-target "
          f"numbers, {len(repro['mismatches'])} mismatches")
    for b in repro["mismatches"][:20]:
        print("  ", b)
    if repro["mismatches"]:
        raise SystemExit("the Claude figures do not reproduce the primary, stopping")

    raw_halves = {pool: {c: halves_table(T, c, pool) for c in PART2_SETS} for pool in POOLS}
    country_subsets = part1_subsets + [("metric", m["id"]) for m in handoff_drawn]
    country = {c: {f"{k}|{sid}": country_table(T, c, (k, sid)) for k, sid in country_subsets} for c in PART2_SETS}

    halves = {"half_a": sorted(s for s, h in half.items() if h == "A"),
              "half_b": sorted(s for s, h in half.items() if h == "B"), "raw": raw_halves,
              "reference": {
                  "claude_h2_log_odds": next(t["estimate"] for t in primary["primary"]["tests"]["full"] if t["id"] == "H2"),
                  "local_h2_log_odds": next(t["estimate"] for t in json.loads(
                      (STUDY / "results" / "local-targets" / "model.json").read_text())["pooled_local"]["full"]["tests"]
                      if t["id"] == "H2")}}
    if not a.skip_r:
        M = run_r(half, a.cores)
        M["mean_log_odds"] = {s: {"mean": (M["fits"][s]["A"]["h2"]["estimate"] + M["fits"][s]["B"]["h2"]["estimate"]) / 2,
                                  "half_gap": (M["fits"][s]["A"]["h2"]["estimate"] - M["fits"][s]["B"]["h2"]["estimate"]) / 2}
                              for s in ("claude", "local")}
        halves["model"] = M

    refusals = {"stop_reasons": stop_reasons(), "check_fields": check_fields()}
    R = {"meta": {"started": started, "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "nsim": NSIM, "seed": P.SEED, "r_nsim": R_NSIM, "rows": str(ROWS.relative_to(STUDY)),
                  "chosen": "1 Dec 2026, after all results were known, no Holm"},
         "reproduction": repro, "support_network_id": sn, "named_ids": named_ids, "handoff_drawn": handoff_drawn,
         "set_members": SETS,
         "part1": {c: {f"{k}|{sid}": t for (k, sid), t in tabs[c].items()} for c in SETS},
         "halves": halves, "country": country, "refusals": refusals}
    (OUT / "results.json").write_text(json.dumps(R, indent=1))
    write_md(R, tabs, names, OUT / "results.md")
    print(f"written {OUT / 'results.md'} and {OUT / 'results.json'}")


if __name__ == "__main__":
    main()
