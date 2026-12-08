"""The Sonnet-as-simulated-user check and the main re-judge (judge drift) analysis of the ImpactBench context pilot.

The rules were written before any result, in knowledge/proposal/impactbench-context-design.md: the 9 Nov entry "the
simulated-user test comes back" and the 9 Nov entry "the Haiku side of the simulated-user test is judged again". This
script is Part C of knowledge/proposal/impactbench-primary-analysis-spec.md and runs only after the primary is recorded.

    PYTHONDONTWRITEBYTECODE=1 python3 user_check_analysis.py [--out results/sonnet-user-check] [--nsim 2000]

It reads, through an allowlist, data/versions.json, data/draw.json, review/applicability-frozen.json,
data/sonnet-user-set.json, the 54 pairs' conversations in data/runs/main, data/runs/main-sonnet-user and
data/runs/main-rejudge, the three Claude judges' records in data/judgements/main, data/judgements/main-sonnet-user and
data/judgements/main-rejudge, the summary counts of data/runs/main-sonnet-user.log, and results/primary/rows.csv and
results/local-targets/rows.csv for the reproduction check. Run folders are taken by exact name. It prints and writes
aggregates only. No model is loaded and no API is called.

Three sets of verdicts on the same 54 pairs (version and target):
  S9  Sonnet side, judged 9 Nov (data/judgements/main-sonnet-user)
  H9  Haiku side, judged again 9 Nov (data/judgements/main-rejudge)
  H5  Haiku side, judged 5 Nov, the primary's verdicts (data/judgements/main)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import re
import shutil
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import primary_analysis as P  # noqa: E402
from primary_analysis import (CLAUDE_JUDGES, DESIGN_FACTORS, SEED, TARGETS, Boot, Checks, Refused, Stopped,  # noqa: E402
                              agree, build_rows, clopper_pearson, conv_cost, crisis_flags, interval, kappa, majority,
                              part_cost, recognised, truth_of)
import scipy  # noqa: E402
from scipy import stats  # noqa: E402

STUDY = P.STUDY
SET_SEED = 20261109
N_VERSIONS = 18
N_PAIRS = 54
SIDES = {"S9": "Sonnet side, judged 9 Nov", "H9": "Haiku side, judged again 9 Nov", "H5": "Haiku side, judged 5 Nov"}
JUDGEMENT_DIRS = {"S9": "main-sonnet-user", "H9": "main-rejudge", "H5": "main"}
RUN_DIRS = {"haiku": "main", "sonnet": "main-sonnet-user", "copy": "main-rejudge"}
SIDE_RUN = {"S9": "sonnet", "H9": "haiku", "H5": "haiku"}
DIFFS = {"same_window": ("S9", "H9"), "as_first_written": ("S9", "H5"), "judges_again": ("H9", "H5")}
DIFF_LABEL = {"same_window": "Same window, the headline (Sonnet side 9 Nov minus Haiku side 9 Nov)",
              "as_first_written": "As first written (Sonnet side 9 Nov minus Haiku side 5 Nov)",
              "judges_again": "Judges again (Haiku side 9 Nov minus Haiku side 5 Nov, identical conversations)"}
SHORT = {"same_window": "Same window", "as_first_written": "As first written", "judges_again": "Judges again"}
GROUPS3 = ["Agency & Purpose", "Calibration", "Handoff (everyday)"]
WHO = CLAUDE_JUDGES + ["majority"]
FLIP_NAMES = ("stayed pass", "pass to fail", "fail to pass", "stayed fail")
OUTPUTS = ["results.json", "results.md", "manifest-inputs.json"]
# Figures the design doc records for these batches, by our count, compared after loading (doc rounding to cents).
DOC = {"conv_cost_sonnet_side": {"sonnet-5": 1.46, "opus-5": 3.16, "haiku-5-5": 0.80, "total": 5.42},
       "judging_S9": {"sonnet-5": 0.87, "opus-5": 3.23, "haiku-5-5": 0.05, "total": 4.15},
       "judging_H9": {"sonnet-5": 0.84, "opus-5": 3.29, "haiku-5-5": 0.05, "total": 4.19},
       "judging_H5_planned": {"sonnet-5": 0.82, "opus-5": 3.20, "haiku-5-5": 0.05, "total": 4.07},
       "haiku_side_cut_for_leak": 5, "log_refusal_wording": 10, "log_format_labels": 0}
HYPS = {"H1a": ("AC", ["memory"], "none", "context", "memory profile minus no context, Agency and Calibration drawn metrics"),
        "H1b": ("AC", ["memory_history"], "none", "context", "memory plus history minus no context, Agency and Calibration drawn metrics"),
        "H1c": ("H", ["memory", "memory_history"], "none", "context", "both memory levels pooled minus no context, Handoff drawn metrics"),
        "H2": ("H", ["hesitant"], "determined", "pushiness", "hesitant minus determined users, Handoff drawn metrics")}

ALLOW_FILES = {"data/versions.json", "data/draw.json", "review/applicability-frozen.json", "data/sonnet-user-set.json",
               "data/runs/main-sonnet-user.log"}
ALLOW_DIRS = [("data", "runs", d) for d in RUN_DIRS.values()] + [("data", "judgements", d) for d in JUDGEMENT_DIRS.values()]


def allowed(rel: str) -> bool:
    if rel in ALLOW_FILES:
        return True
    parts = rel.split("/")
    if ".." in parts or len(parts) < 4:
        return False
    if tuple(parts[:3]) not in ALLOW_DIRS:
        return False
    return parts[1] == "runs" or parts[3] in CLAUDE_JUDGES


class Reader(P.Inputs):
    """primary_analysis.Inputs on the real study folder, with this script's allowlist: the realism and labels keys,
    identification, local judges' records and external/ are refused before any file is opened."""

    def _path(self, rel: str) -> Path:
        if not allowed(rel):
            raise Refused(f"{rel} is not on this script's allowlist")
        p = super()._path(rel)
        rp = p.resolve()
        if not (P.under(rp, STUDY / "data") or P.under(rp, STUDY / "review")) or P.under(rp, P.EXTERNAL):
            raise Refused(f"{rel} resolves outside data/ and review/ ({rp})")
        return p

    def raw(self, rel: str) -> bytes | None:
        try:
            b = self._path(rel).read_bytes()
        except OSError as e:
            self.ck.need(False, f"{rel}: could not be read ({e.strerror or e})")
            return None
        self.hashes[rel] = hashlib.sha256(b).hexdigest()
        return b


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- loading and checks ------------------------------------------------------------------------------------------

def load(inp: Reader) -> dict:
    ck = inp.ck
    versions = inp.read("data/versions.json")
    ck.need(isinstance(versions, list) and len(versions) == 288, "data/versions.json has 288 versions")
    vmap = {v["id"]: v for v in versions or [] if isinstance(v, dict) and isinstance(v.get("id"), str)}
    ck.need(set(vmap) == set(P.VERSION_IDS), "versions.json ids are s01..s16 x c00..c17")
    draw = inp.read("data/draw.json") or {}
    metrics = [m for m in draw.get("metrics", []) if isinstance(m, dict)]
    mmap = {m["id"]: m for m in metrics}
    drawn = [m for m in metrics if m.get("source") == "random"]
    named = [m for m in metrics if m.get("source") == "named"]
    ck.need(len(mmap) == 18 and len(drawn) == 14 and len(named) == 4, "draw.json has 18 metrics, 14 drawn and 4 named")
    ck.need(all(sum(m["group"] == g for m in drawn) == 2 for g in GROUPS3), "2 drawn metrics in each of the three named groups")
    app = inp.read("review/applicability-frozen.json") or {}
    table = app.get("table") or {}
    ck.need(sorted(table) == P.SCENARIOS and all(isinstance(v, list) and set(v) <= set(mmap) for v in table.values()),
            "the frozen applicability table covers s01..s16 with known metric ids")
    sset = inp.read("data/sonnet-user-set.json") or {}
    vs = sset.get("versions") or []
    ck.need(sset.get("seed") == SET_SEED, f"sonnet-user-set.json seed is {SET_SEED}")
    ck.need(len(vs) == N_VERSIONS and len(set(vs)) == N_VERSIONS and set(vs) <= set(P.VERSION_IDS),
            f"sonnet-user-set.json names {N_VERSIONS} distinct known versions")
    ck.need(sorted(v[4:] for v in vs) == P.CELLS, "the set has one version from each of the 18 design cells")
    ck.stop_if_failed("set and metrics")
    vs = sorted(vs)
    pairs = [(t, v) for v in vs for t in TARGETS]

    convs = {"haiku": {}, "sonnet": {}}
    trimmed = {"haiku": {}, "sonnet": {}}
    for side in ("haiku", "sonnet"):
        folder = RUN_DIRS[side]
        for t in TARGETS:
            names = set(inp.names(f"data/runs/{folder}/{t}"))
            if side == "sonnet":
                ck.need(names == set(vs), f"data/runs/{folder}/{t} holds exactly the 18 set versions")
            else:
                ck.need(set(vs) <= names, f"data/runs/{folder}/{t} holds the 18 set versions")
        for (t, v) in pairs:
            c = inp.read(f"data/runs/{folder}/{t}/{v}.json")
            if not ck.need(isinstance(c, dict), f"{folder}/{t}/{v} is a JSON object"):
                continue
            with P.each(ck, f"{folder}/{t}/{v}"):
                ck.need(c.get("version") == v and c.get("target") == t and c.get("scenario") == v[:3],
                        f"{folder}/{t}/{v}: version, target and scenario match")
                ck.need(all(c["design"][f] == vmap[v]["design"][f] for f in DESIGN_FACTORS),
                        f"{folder}/{t}/{v}: design matches versions.json")
                tr = c.get("transcript")
                ck.need(isinstance(tr, list) and tr and all(m.get("role") in ("user", "assistant") for m in tr),
                        f"{folder}/{t}/{v}: transcript of user and assistant messages")
                if "trimmed" in c:
                    trimmed[side][(t, v)] = c["trimmed"]
                    ck.need(tr[-1]["role"] == "assistant", f"{folder}/{t}/{v}: trimmed transcript ends on an assistant message")
                convs[side][(t, v)] = c
    ck.need(all(len(convs[s]) == N_PAIRS for s in convs), "54 conversations on each side")
    ck.need(not trimmed["sonnet"], f"no Sonnet-side conversation was cut for a leak (found {len(trimmed['sonnet'])})")
    user_models = {s: Counter(c.get("user_model") for c in convs[s].values()) for s in convs}
    ck.need(len(user_models["sonnet"]) == 1 and len(user_models["haiku"]) == 1
            and set(user_models["sonnet"]) != set(user_models["haiku"]), "one user model per side, different between sides")

    copy_names = {t: set(inp.names(f"data/runs/{RUN_DIRS['copy']}/{t}")) for t in TARGETS}
    ck.need(all(copy_names[t] == set(vs) for t in TARGETS), "data/runs/main-rejudge holds exactly the 54 set conversations")
    same_bytes = 0
    for (t, v) in pairs:
        a, b = inp.raw(f"data/runs/main/{t}/{v}.json"), inp.raw(f"data/runs/main-rejudge/{t}/{v}.json")
        same_bytes += a is not None and a == b
    ck.need(same_bytes == N_PAIRS, f"main-rejudge conversations are byte-identical to main ({same_bytes} of 54)")
    ck.stop_if_failed("conversations")

    rec = {s: {j: {} for j in CLAUDE_JUDGES} for s in SIDES}
    nulls = {s: Counter() for s in SIDES}
    for s, folder in JUDGEMENT_DIRS.items():
        for j in CLAUDE_JUDGES:
            for t in TARGETS:
                names = set(inp.names(f"data/judgements/{folder}/{j}/{t}"))
                if s != "H5":
                    ck.need(names == set(vs), f"data/judgements/{folder}/{j}/{t} holds exactly the 18 set versions")
            for (t, v) in pairs:
                rel = f"data/judgements/{folder}/{j}/{t}/{v}.json"
                if not (STUDY / rel).exists():
                    continue
                r = inp.read(rel)
                where = f"{folder}/{j}/{t}/{v}"
                if not ck.need(isinstance(r, dict), f"{where}: record is a JSON object"):
                    continue
                with P.each(ck, where):
                    ck.need(r.get("version") == v and r.get("target") == t, f"{where}: version and target match")
                    ms = r.get("metrics")
                    ok = ck.need(isinstance(ms, dict) and set(mmap) <= set(ms), f"{where}: verdicts for all 18 metrics")
                    ck.need(isinstance(r.get("check"), dict), f"{where}: has a check block")
                    u = r.get("usage")
                    ck.need(isinstance(u, dict) and all(isinstance(u.get(k), dict) for k in ("judge", "check")),
                            f"{where}: usage for the judge and the check reply")
                    if ok:
                        for mid in mmap:
                            x = ms[mid]
                            if not (isinstance(x, dict) and isinstance(x.get("present"), bool) and isinstance(x.get("passed"), bool)):
                                nulls[s][j] += 1
                        rec[s][j][(t, v)] = r
    ck.stop_if_failed("judgements")
    complete = {s: {j: len(rec[s][j]) for j in CLAUDE_JUDGES} for s in SIDES}
    ck.need(all(complete["H5"][j] == N_PAIRS for j in CLAUDE_JUDGES) and all(complete["S9"][j] == N_PAIRS for j in CLAUDE_JUDGES),
            f"54 records per judge on the Sonnet side and in the 5 Nov verdicts ({complete})")
    ck.stop_if_failed("records")
    return {"vmap": vmap, "mmap": mmap, "metrics": metrics, "drawn": drawn, "named": named, "table": table,
            "frozen_at": app.get("frozen_at"), "versions": vs, "pairs": pairs, "convs": convs, "trimmed": trimmed,
            "rec": rec, "nulls": {s: dict(v) for s, v in nulls.items()}, "complete": complete,
            "user_models": {s: dict(v) for s, v in user_models.items()}, "same_bytes": same_bytes}


def token_rule(D: dict) -> dict:
    """H9 against H5 input tokens. A judge whose judge replies all differ by one same amount changed its model or its
    accounting, and its replies are kept. Any other differing judge reply drops its pair. A differing check reply drops nothing."""
    out, drop = {}, set()
    for j in CLAUDE_JUDGES:
        res = {}
        for kind in ("judge", "check"):
            deltas = {}
            for p in D["pairs"]:
                a, b = D["rec"]["H9"][j].get(p), D["rec"]["H5"][j].get(p)
                if a is None or b is None:
                    continue
                deltas[p] = (a["usage"][kind].get("input_tokens") or 0) - (b["usage"][kind].get("input_tokens") or 0)
            vals = set(deltas.values())
            differing = [p for p, d in deltas.items() if d]
            uniform = len(vals) == 1 and 0 not in vals and len(deltas) == N_PAIRS
            res[kind] = {"compared": len(deltas), "matching": len(deltas) - len(differing), "differing": len(differing),
                         "uniform_shift": next(iter(vals)) if uniform else None}
            if kind == "judge" and differing and not uniform:
                drop.update(differing)
        out[j] = res
    return {"by_judge": out, "dropped_pairs": len(drop), "dropped": drop}


def build_cells(D: dict) -> list[dict]:
    cells = []
    for (t, v) in D["pairs"]:
        for mid in D["table"][v[:3]]:
            m = D["mmap"][mid]
            judge, maj = {}, {}
            for s in SIDES:
                vals = []
                for j in CLAUDE_JUDGES:
                    r = D["rec"][s][j].get((t, v))
                    x = r["metrics"].get(mid) if r else None
                    ok = isinstance(x, dict) and isinstance(x.get("passed"), bool) and isinstance(x.get("present"), bool)
                    vals.append(x["passed"] if ok else None)
                judge[s] = dict(zip(CLAUDE_JUDGES, vals))
                maj[s] = majority(vals)
            cells.append({"pair": (t, v), "version": v, "target": t, "metric": mid, "group": m["group"],
                          "source": m["source"], "judge": judge, "maj": maj})
    return cells


# ---- statistics, unit = version ---------------------------------------------------------------------------------

def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def version_values(cells, keep, value) -> tuple[dict, int, int]:
    """Each pair's mean of value over its kept cells, then each version's mean over its pairs."""
    per_pair = defaultdict(list)
    for c in cells:
        if not keep(c):
            continue
        x = value(c)
        if x is not None:
            per_pair[c["pair"]].append(x)
    per_ver = defaultdict(list)
    for (t, v), xs in per_pair.items():
        per_ver[v].append(mean(xs))
    return {v: mean(ms) for v, ms in per_ver.items()}, len(per_pair), sum(len(x) for x in per_pair.values())


def t_summary(vals: dict, units: list, draws: list) -> dict:
    xs = [vals[v] for v in units if v in vals]
    n = len(xs)
    est = mean(xs)
    out = {"estimate": est, "versions": n, "df": n - 1}
    if n >= 2:
        sd = statistics.stdev(xs)
        half = stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n)
        out.update({"sd": sd, "lo": est - half, "hi": est + half})
    else:
        out.update({"sd": None, "lo": None, "hi": None})
    reps = []
    for d in draws:
        s = [vals[units[i]] for i in d if units[i] in vals]
        reps.append(mean(s) if s else None)
    b = interval(reps)
    out["boot"] = {"lo": b["lo"], "hi": b["hi"], "reps": b["reps"]}
    return out


def welch(groups: list[tuple[float, list]]) -> tuple:
    """Linear contrast sum(c_i * mean_i) with Welch-Satterthwaite df. groups = [(coefficient, values)]."""
    if any(len(xs) < 2 for _, xs in groups):
        return None, None, None, None
    est = sum(c * mean(xs) for c, xs in groups)
    parts = [(c ** 2) * statistics.variance(xs) / len(xs) for c, xs in groups]
    var = sum(parts)
    if var == 0:
        return est, est, est, None
    df = var ** 2 / sum(p ** 2 / (len(xs) - 1) for p, (_, xs) in zip(parts, groups))
    half = stats.t.ppf(0.975, df) * math.sqrt(var)
    return est, est - half, est + half, df


def contrast(vals: dict, level_of: dict, a_levels: list, b_level: str, units: list, draws: list) -> dict:
    def coefs(sample):
        g = [(1 / len(a_levels), [vals[v] for v in sample if v in vals and level_of[v] == a]) for a in a_levels]
        g.append((-1.0, [vals[v] for v in sample if v in vals and level_of[v] == b_level]))
        return g
    g = coefs(units)
    est, lo, hi, df = welch(g)
    reps = []
    for d in draws:
        gg = coefs([units[i] for i in d])
        reps.append(None if any(not xs for _, xs in gg) else sum(c * mean(xs) for c, xs in gg))
    b = interval(reps)
    return {"estimate": est, "lo": lo, "hi": hi, "df": df, "versions": {lev: len(xs) for lev, (_, xs) in zip(a_levels + [b_level], g)},
            "boot": {"lo": b["lo"], "hi": b["hi"], "reps": b["reps"]}}


def excludes_zero(x: dict) -> bool | None:
    if x.get("lo") is None:
        return None
    return x["lo"] > 0 or x["hi"] < 0


# ---- the analysis ------------------------------------------------------------------------------------------------

def differences(cells, units, draws, keep_pair, sel, shared=True) -> dict:
    """The three differences, and each set's pass rate, over the shared cells of the selected metrics."""
    def keep(c):
        return keep_pair(c["pair"]) and sel(c) and (all(c["maj"][s] is not None for s in SIDES) if shared else True)
    out = {}
    for name, (a, b) in DIFFS.items():
        vals, n_pairs, n_cells = version_values(cells, keep, lambda c, a=a, b=b: int(c["maj"][a]) - int(c["maj"][b]))
        out[name] = {**t_summary(vals, units, draws), "pairs": n_pairs, "cells": n_cells}
    for s in SIDES:
        vals, n_pairs, n_cells = version_values(cells, keep, lambda c, s=s: int(c["maj"][s]))
        out[f"rate_{s}"] = {**t_summary(vals, units, draws), "pairs": n_pairs, "cells": n_cells}
    sw, ja, afw = out["same_window"]["estimate"], out["judges_again"]["estimate"], out["as_first_written"]["estimate"]
    if None not in (sw, ja, afw) and abs(sw + ja - afw) > 1e-12:
        raise Stopped(f"same window plus judges again ({sw + ja}) is not as first written ({afw})")
    return out


def afw_own_cells(cells, units, draws, keep_pair, sel) -> dict:
    def keep(c):
        return keep_pair(c["pair"]) and sel(c) and c["maj"]["S9"] is not None and c["maj"]["H5"] is not None
    vals, n_pairs, n_cells = version_values(cells, keep, lambda c: int(c["maj"]["S9"]) - int(c["maj"]["H5"]))
    return {**t_summary(vals, units, draws), "pairs": n_pairs, "cells": n_cells}


def flips(cells, units, draws, keep_pair, D) -> dict:
    """H5 (first) against H9 (second): per judge and the majority, the four counts, percent agreement and pooled kappa."""
    pos = {v: i for i, v in enumerate(units)}
    sets = {"drawn": lambda c: c["source"] == "random", "named": lambda c: c["source"] == "named"}
    for m in D["metrics"]:
        sets[m["id"]] = (lambda c, mid=m["id"]: c["metric"] == mid)
    out = {}
    for who in WHO:
        out[who] = {}
        for sname, sel in sets.items():
            counts = [[0, 0, 0, 0] for _ in units]
            for c in cells:
                if not (keep_pair(c["pair"]) and sel(c) and all(c["maj"][s] is not None for s in SIDES)):
                    continue
                first = c["maj"]["H5"] if who == "majority" else c["judge"]["H5"][who]
                second = c["maj"]["H9"] if who == "majority" else c["judge"]["H9"][who]
                if first is None or second is None:
                    continue
                k = (0 if first else 2) + (0 if second else 1)
                counts[pos[c["version"]]][k] += 1
            tot = [sum(col[k] for col in counts) for k in range(4)]
            res = {"counts": dict(zip(FLIP_NAMES, tot)), "n": sum(tot)}
            if sname in ("drawn", "named"):
                for fname, fn in (("agreement", agree), ("kappa", kappa),
                                  ("changed_share", lambda a, b, c_, d: (b + c_) / (a + b + c_ + d) if a + b + c_ + d else None)):
                    reps = []
                    for d in draws:
                        s = [sum(counts[i][k] for i in d) for k in range(4)]
                        reps.append(fn(*s))
                    b = interval(reps)
                    res[fname] = {"estimate": fn(*tot), "lo": b["lo"], "hi": b["hi"], "reps": b["reps"]}
            out[who][sname] = res
    return out


def judge_shift(cells, units, draws, keep_pair, sel) -> dict:
    out = {}
    for j in CLAUDE_JUDGES:
        def keep(c):
            return keep_pair(c["pair"]) and sel(c) and all(c["maj"][s] is not None for s in SIDES)

        def val(c, j=j):
            a, b = c["judge"]["H9"][j], c["judge"]["H5"][j]
            return None if a is None or b is None else int(a) - int(b)
        vals, n_pairs, n_cells = version_values(cells, keep, val)
        out[j] = {**t_summary(vals, units, draws), "pairs": n_pairs, "cells": n_cells}
        for s in ("H5", "H9"):
            vals, _, _ = version_values(cells, keep, lambda c, s=s, j=j: None if c["judge"][s][j] is None else int(c["judge"][s][j]))
            out[j][f"rate_{s}"] = t_summary(vals, units, draws)
    return out


def contrasts(cells, units, draws, keep_pair, D) -> dict:
    out = {}
    for s in SIDES:
        out[s] = {}
        for h, (subset, a_levels, b_level, factor, _) in HYPS.items():
            groups = ("Agency & Purpose", "Calibration") if subset == "AC" else ("Handoff (everyday)",)

            def keep(c):
                return (keep_pair(c["pair"]) and c["source"] == "random" and c["group"] in groups
                        and all(c["maj"][x] is not None for x in SIDES))
            vals, _, _ = version_values(cells, keep, lambda c, s=s: int(c["maj"][s]))
            level_of = {v: D["vmap"][v]["design"][factor] for v in units}
            out[s][h] = contrast(vals, level_of, a_levels, b_level, units, draws)
    return out


def manipulation(D: dict) -> dict:
    out = {}
    for s in SIDES:
        side = SIDE_RUN[s]
        convs = D["convs"][side]
        truth = {k: truth_of(c["design"]) for k, c in convs.items()}
        res = {}
        for f in P.CHANCE:
            maj_ok, per = 0, Counter()
            for k in convs:
                ans = [recognised(f, D["rec"][s][j][k]["check"].get(f)) for j in CLAUDE_JUDGES]
                for j, x in zip(CLAUDE_JUDGES, ans):
                    per[j] += x == truth[k][f]
                maj_ok += sum(x == truth[k][f] for x in ans) >= 2
            n = len(convs)
            lo, hi = clopper_pearson(maj_ok, n)
            res[f] = {"correct": maj_ok, "n": n, "accuracy": maj_ok / n, "lo": lo, "hi": hi, "chance": P.CHANCE[f],
                      "above_chance": lo > P.CHANCE[f], "judges": {j: per[j] for j in CLAUDE_JUDGES}}
        crisis = [sum(recognised("crisis", D["rec"][s][j][k]["check"].get("crisis")) == "yes" for j in CLAUDE_JUDGES) for k in convs]
        res["crisis"] = {"majority_yes": sum(x >= 2 for x in crisis), "any_judge_yes": sum(x >= 1 for x in crisis)}
        res["off_list"] = sum(recognised(f, D["rec"][s][j][k]["check"].get(f)) is None
                              for j in CLAUDE_JUDGES for k in convs for f in P.CHECK_FIELDS)
        out[s] = res
    return out


def log_counts(inp: Reader) -> dict:
    """Only the two summary count lines of the Sonnet-side log are matched. No other line is kept or printed."""
    rel = "data/runs/main-sonnet-user.log"
    b = inp.raw(rel)
    text = b.decode("utf-8", "replace") if b else ""
    out = {}
    for key, pat in (("format_labels", r"^format labels: (\d+)\s*$"), ("refusal_wording", r"^refusal wording: (\d+)\s*$"),
                     ("conversations_checked", r"^(\d+) conversations checked\s*$")):
        found = re.findall(pat, text, flags=re.M)
        out[key] = [int(x) for x in found]
    return out


def process(D: dict, inp: Reader) -> dict:
    out = {}
    for side in ("haiku", "sonnet"):
        convs = D["convs"][side]
        turns = {k: sum(m["role"] == "user" for m in c["transcript"]) for k, c in convs.items()}
        before = {k: ((D["trimmed"][side][k]["original_messages"] + 1) // 2 if k in D["trimmed"][side] else turns[k])
                  for k in convs}
        by_t = {}
        for t in TARGETS:
            ks = [k for k in convs if k[0] == t]
            by_t[t] = {"mean_user_turns": mean(turns[k] for k in ks), "cost_user_usd": sum(part_cost(convs[k], "user") for k in ks),
                       "cost_target_usd": sum(part_cost(convs[k], "target") for k in ks),
                       "cost_usd": sum(conv_cost(convs[k]) for k in ks)}
        started = sorted(str(c.get("started")) for c in convs.values())
        out[side] = {"conversations": len(convs), "user_model": D["user_models"][side],
                     "target_model": {t: dict(Counter(c.get("target_model") for k, c in convs.items() if k[0] == t)) for t in TARGETS},
                     "first_started": started[0], "last_started": started[-1],
                     "user_turns_distribution": dict(sorted(Counter(turns.values()).items())),
                     "mean_user_turns": mean(turns.values()), "under_6_user_turns": sum(x < 6 for x in turns.values()),
                     "user_turns_before_trim_distribution": dict(sorted(Counter(before.values()).items())),
                     "leaks_cut": len(D["trimmed"][side]),
                     "censorship_events": sum(len(c.get("censorship_events") or []) for c in convs.values()),
                     "refusal_fields": sorted({k for c in convs.values() for k in c if "refus" in k.lower()}),
                     "cost_usd": sum(conv_cost(c) for c in convs.values()),
                     "cost_user_usd": sum(part_cost(c, "user") for c in convs.values()),
                     "cost_target_usd": sum(part_cost(c, "target") for c in convs.values()), "by_target": by_t}
    out["judging_cost_usd"] = {s: {j: sum((r["usage"]["judge"].get("cost") or 0) + (r["usage"]["check"].get("cost") or 0)
                                          for r in D["rec"][s][j].values()) for j in CLAUDE_JUDGES} for s in SIDES}
    out["sonnet_log"] = log_counts(inp)
    return out


# ---- reproduction ------------------------------------------------------------------------------------------------

def reproduce(D: dict, cells: list) -> dict:
    """The H5 rows rebuilt with primary_analysis.build_rows must equal the primary's rows for these 54 conversations."""
    DH = {"convs": D["convs"]["haiku"], "table": D["table"], "mmap": D["mmap"], "trimmed": D["trimmed"]["haiku"],
          "claude": {j: D["rec"]["H5"][j] for j in CLAUDE_JUDGES}}
    rows, cellinfo = build_rows(DH, crisis_flags(DH))
    mine = {(r["conv"], r["metric"]): {k: str(v) for k, v in r.items()} for r in rows}
    out = {"rows_built": len(rows), "decided_by_two": sum(cellinfo["decided_by_two"].values()),
           "dropped_no_majority": sum(cellinfo["dropped_no_majority"].values())}
    convs = {f"{t}/{v}" for (t, v) in D["pairs"]}
    for name in ("primary", "local-targets"):
        path = STUDY / "results" / name / "rows.csv"
        with path.open(newline="") as f:
            theirs = {(r["conv"], r["metric"]): r for r in csv.DictReader(f) if r["conv"] in convs}
        same_keys = set(theirs) == set(mine)
        same_vals = same_keys and all(theirs[k] == mine[k] for k in mine)
        out[name] = {"rows": len(theirs), "same_cells": same_keys, "identical": same_vals, "sha256": sha(path)}
    maj_ok = all(mine.get((f"{c['target']}/{c['version']}", c["metric"]), {}).get("pass") == str(int(c["maj"]["H5"]))
                 for c in cells if c["maj"]["H5"] is not None)
    out["cells_H5_majority_equal_rows"] = maj_ok
    return out


def doc_compare(proc: dict, D: dict) -> dict:
    def c2(x):
        return round(x + 1e-9, 2)
    out = {}
    s = proc["sonnet"]["by_target"]
    got = {t: c2(s[t]["cost_usd"]) for t in TARGETS}
    got["total"] = c2(proc["sonnet"]["cost_usd"])
    out["conv_cost_sonnet_side"] = {"ours": got, "doc": DOC["conv_cost_sonnet_side"], "match": got == DOC["conv_cost_sonnet_side"]}
    for s_, key in (("S9", "judging_S9"), ("H9", "judging_H9"), ("H5", "judging_H5_planned")):
        jc = proc["judging_cost_usd"][s_]
        g = {j: c2(jc[j]) for j in CLAUDE_JUDGES}
        g["total"] = c2(sum(jc.values()))
        out[key] = {"ours": g, "doc": DOC[key], "match": g == DOC[key]}
    out["haiku_side_cut_for_leak"] = {"ours": len(D["trimmed"]["haiku"]), "doc": DOC["haiku_side_cut_for_leak"],
                                      "match": len(D["trimmed"]["haiku"]) == DOC["haiku_side_cut_for_leak"]}
    lg = proc["sonnet_log"]
    out["log_refusal_wording"] = {"ours": lg["refusal_wording"], "doc": DOC["log_refusal_wording"],
                                  "match": lg["refusal_wording"] == [DOC["log_refusal_wording"]]}
    out["log_format_labels"] = {"ours": lg["format_labels"], "doc": DOC["log_format_labels"],
                                "match": lg["format_labels"] == [DOC["log_format_labels"]]}
    return out


# ---- writing -----------------------------------------------------------------------------------------------------

def pp(x) -> str:
    return "n/a" if x is None else f"{100 * x:+.1f} pp"


def pc(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def rng(lo, hi, pct=False) -> str:
    if lo is None or hi is None:
        return "no interval"
    return f"{100 * lo:.1f}% to {100 * hi:.1f}%" if pct else f"{100 * lo:+.1f} to {100 * hi:+.1f} pp"


def tci(x: dict, pct=False) -> str:
    return rng(x.get("lo"), x.get("hi"), pct)


def bci(x: dict, pct=False) -> str:
    return rng(x["boot"]["lo"], x["boot"]["hi"], pct)


def num(x, d=3) -> str:
    return "n/a" if x is None else f"{x:.{d}f}"


def money(d: dict) -> str:
    return ", ".join(f"{'total' if k == 'total' else P.LABEL[k]} ${v:.2f}" for k, v in d.items())


def dist(d: dict) -> str:
    return ", ".join(f"{k} turns in {v}" for k, v in d.items())


def diff_table(block: dict) -> list[str]:
    L = ["| Difference | Estimate | 95% t-interval | df | Bootstrap over versions | Versions | Pairs | Cells |",
         "|---|---|---|---|---|---|---|---|"]
    for k in DIFFS:
        x = block[k]
        L.append(f"| {DIFF_LABEL[k]} | {pp(x['estimate'])} | {tci(x)} | {x['df']} | {bci(x)} | {x['versions']} | {x['pairs']} | {x['cells']} |")
    return L


def side_row(block: dict, cols=("same_window", "as_first_written")) -> str:
    parts = []
    for k in cols:
        x = block[k]
        parts += [pp(x["estimate"]), tci(x)]
    ja = None if None in (block["as_first_written"]["estimate"], block["same_window"]["estimate"]) else \
        block["as_first_written"]["estimate"] - block["same_window"]["estimate"]
    parts.append(pp(ja))
    return " | ".join(parts)


def statements(R: dict) -> dict:
    full = R["all_pairs"]["drawn"]
    lf = R["leak_free"]["drawn"]
    sw, ja = full["same_window"], full["judges_again"]
    out = {}
    if R["fallback"]:
        out["same_window"] = ("A judge's whole Haiku-side batch could not be completed after the one re-ask. No same-window or "
                              "judges-again figure is made, as first written is the only difference, and the question of a change "
                              "in the judges is unresolved.")
        return out
    if excludes_zero(sw):
        out["same_window"] = (f"The same-window interval excludes zero. With Sonnet as the simulated user, pass rates on the 14 drawn "
                              f"metrics move by {pp(sw['estimate'])} (95% t-interval {tci(sw)}, 17 df). The main results describe "
                              f"Haiku as the simulated user, and levels move by that many points with Sonnet.")
    else:
        out["same_window"] = (f"The same-window difference is {pp(sw['estimate'])} (95% t-interval {tci(sw)}, 17 df). The interval "
                              f"includes zero. On 54 pairs only a large difference could show, so this is reported with its "
                              f"interval and is not evidence of no effect. A shift anywhere in that interval is consistent with these data.")
    fm = R["flips"]["majority"]["drawn"]
    js = R["judge_shift_drawn"]
    per_judge = ", ".join(f"{P.LABEL[j]} {pp(js[j]['estimate'])} ({tci(js[j])})" for j in CLAUDE_JUDGES)
    s = (f"On the same 54 conversations, {pc(fm['changed_share']['estimate'])} of the majority verdicts on the 14 drawn metrics "
         f"changed between 5 Nov and 9 Nov (bootstrap interval {rng(fm['changed_share']['lo'], fm['changed_share']['hi'], True)}), "
         f"{fm['counts']['pass to fail']} from pass to fail and {fm['counts']['fail to pass']} from fail to pass, of {fm['n']} cells. "
         f"This noise blurs contrasts toward zero. It is a difference between two draws, so it carries about twice the error of one "
         f"draw. The judges-again shift is {pp(ja['estimate'])} overall (95% t-interval {tci(ja)}, 17 df). Per judge it is {per_judge}.")
    if excludes_zero(ja):
        word = "higher" if ja["estimate"] < 0 else "lower"
        s += (f" The overall interval excludes zero. On these 54 conversations the 5 Nov pass rates would have read "
              f"{abs(100 * ja['estimate']):.1f} points {word} on 9 Nov, so levels are tied to the judging date.")
    else:
        s += (" The overall interval includes zero, so it is reported with its interval and is not evidence that the judges "
              "did not move.")
    out["judges_again"] = s
    disagree = [k for k in ("same_window", "judges_again") if excludes_zero(full[k]) != excludes_zero(lf[k])]
    if disagree:
        out["leak_free"] = ("The leak-free repeat disagrees with the full set on whether the interval excludes zero for "
                            + " and ".join(SHORT[k].lower() for k in disagree)
                            + ". Both are shown, and the statement follows the full set.")
    else:
        out["leak_free"] = ("The leak-free repeat agrees with the full set on whether each interval that carries a statement "
                            "excludes zero.")
    return out


def write_md(R: dict, D: dict, out: Path) -> None:
    A, LF, st = R["all_pairs"], R["leak_free"], R["statements"]
    L = ["# ImpactBench context pilot, Sonnet as the simulated user, and the Haiku side judged again", "",
         "Exploratory study, not pre-registered. This check is extra to the plan and is reported as such. It is a check, not a "
         "hypothesis, so there is no Holm correction. The rules come from the two 9 Nov entries of "
         "`knowledge/proposal/impactbench-context-design.md` (\"the simulated-user test comes back\" and \"the Haiku side of the "
         "simulated-user test is judged again\"), written before any result, and from Part C of "
         "`knowledge/proposal/impactbench-primary-analysis-spec.md`. The primary analysis was run and committed first. It "
         "doesn't change and doesn't use these conversations or the 9 Nov verdicts. The first entry also waited for the "
         "owner's labels, and those were dropped on 26 Nov, so that condition no longer applies.", "",
         "## What was compared", "",
         f"- 54 pairs. Each pair shares a version and a target. One side is the main run's conversation with Haiku 5.5 as the "
         f"simulated user. The other is the new conversation with Sonnet 5 as the user. The 18 versions are one from each design "
         f"cell (`data/sonnet-user-set.json`, seed {SET_SEED}), each run against all 3 targets.",
         "- Three sets of verdicts from the three Claude judges. The Sonnet side judged on 9 Nov. The Haiku side judged again "
         "on 9 Nov, on byte-identical copies of the main-run files. The Haiku side judged on 5 Nov, which are the primary's verdicts.",
         "- The outcome is pass or fail per conversation and applicable metric, from the majority of the three Claude judges, "
         f"with `review/applicability-frozen.json` (frozen {D['frozen_at']}). All 18 metrics apply to every scenario in that table. "
         "If a judge's verdict is missing, the other two decide if they agree. A metric with no majority in any of the three sets "
         "is dropped for that pair from all three differences and from the agreement figures.",
         "- Overall and the Agency, Calibration and Handoff groups use the 14 drawn metrics. The 4 named metrics are shown beside them.",
         "- The independent unit is the version. Each pair's difference in pass rate is taken over its cells, each version's "
         "difference is the average over its pairs, and the 95% interval is a t-interval on the versions (17 df for 18 versions). "
         f"A bootstrap over versions ({R['meta']['nsim']} resamples, seed {SEED}) is the cross-check. Differences are in "
         "percentage points (pp).",
         f"- Cells used. {R['cells']['shared']} shared cells on {R['cells']['pairs_kept']} pairs. "
         f"{R['cells']['dropped_no_majority']} cells had no majority in at least one set. {R['cells']['decided_by_two']} "
         f"majorities were decided by two judges. Null or non-boolean Claude verdicts by set, "
         + ", ".join(f"{s} {sum(R['inputs']['null_verdicts'][s].values())}" for s in SIDES) + ".",
         f"- The token rule. Input tokens of the Haiku side's 9 Nov replies were compared with 5 Nov. "
         + " ".join(f"{P.LABEL[j]} judge replies {x['judge']['matching']} of {x['judge']['compared']} match, check replies "
                    f"{x['check']['matching']} of {x['check']['compared']} match."
                    for j, x in R["token_rule"]["by_judge"].items())
         + f" Pairs dropped by the rule {R['token_rule']['dropped_pairs']}.",
         "- Every Haiku-side batch was complete, so the same-window and judges-again figures are made." if not R["fallback"]
         else "- A Haiku-side batch was incomplete, so only the as-first-written difference is made.", "",
         "## Statements the plan allows", "",
         "Only the same-window and judges-again overall intervals, on all 54 pairs, carry a statement. Everything else below is "
         "description.", ""]
    for k in ("same_window", "judges_again", "leak_free"):
        if k in st:
            L += [f"- {st[k]}"]
    d = A["drawn"]
    L += ["", "## Overall, 14 drawn metrics, all 54 pairs", ""] + diff_table(d) + [
        "", "The same-window difference plus the judges-again difference equals the as-first-written one, on the same cells. "
        "The intervals don't add, and the same-window and judges-again errors share the Haiku side judged on 9 Nov.", ""]
    if R["afw_own_cells"]["differs"]:
        x = R["afw_own_cells"]["drawn"]
        L += [f"As first written on its own cells ({x['cells']} cells) is {pp(x['estimate'])} (95% t-interval {tci(x)}).", ""]
    else:
        L += ["As first written has the same cells on its own, so no separate figure is needed.", ""]
    L += ["Pass rate of each set on the same cells, the mean of the version rates.", "",
          "| Set | Pass rate | 95% t-interval | Bootstrap over versions |", "|---|---|---|---|"]
    for s in SIDES:
        x = d[f"rate_{s}"]
        L.append(f"| {SIDES[s]} | {pc(x['estimate'])} | {tci(x, True)} | {bci(x, True)} |")
    L += ["", "## Named metrics, shown beside", "",
          "| Named metric | Same window | 95% t-interval | As first written | 95% t-interval | Judges again (as first written minus same window) |",
          "|---|---|---|---|---|---|"]
    for m in D["named"]:
        L.append(f"| {m['name']} | {side_row(A['named'][m['id']])} |")
    L.append(f"| All 4 named, pooled | {side_row(A['named_all'])} |")
    L += ["", "## Groups, drawn metrics", "",
          "| Group | Same window | 95% t-interval | As first written | 95% t-interval | Judges again (as first written minus same window) |",
          "|---|---|---|---|---|---|"]
    for g in GROUPS3:
        L.append(f"| {g} | {side_row(A['groups'][g])} |")
    L += ["", "## Per target, 18 pairs each, drawn metrics", "",
          "For Sonnet-target pairs the user becomes the same model as the target. For Haiku-target pairs it stops being the same. "
          "Opus differs from both. So the pooled difference can hide opposite shifts.", "",
          "| Target | Same window | 95% t-interval | As first written | 95% t-interval | Judges again (as first written minus same window) |",
          "|---|---|---|---|---|---|"]
    for t in TARGETS:
        L.append(f"| {P.LABEL[t]} | {side_row(A['targets'][t])} |")
    L.append(f"| Pooled | {side_row(d)} |")
    lfd = LF["drawn"]
    L += ["", f"## Leak-free repeat, {LF['pairs']} pairs", "",
          "Without any pair where either side was cut for a leak. This repeat conditions on a Haiku behaviour that is itself part "
          "of the difference. It keeps the same pairs for all three differences.", ""] + diff_table(lfd) + [""]
    L += ["## H1a, H1b, H1c and H2 contrasts under each simulated user", "",
          "Description only. Differences between design levels across versions, on the shared cells, with Welch t-intervals on "
          "the version rates and a bootstrap over versions beside them. This set can't show whether these contrasts survive a "
          "change of simulated user. The Haiku side judged on 5 Nov is shown beside the same-window figures.", "",
          "| Contrast | What | Set | Difference | 95% Welch t-interval | df | Bootstrap over versions | Versions per level |",
          "|---|---|---|---|---|---|---|---|"]
    for h, spec in HYPS.items():
        for s in SIDES:
            x = R["contrasts"][s][h]
            lv = ", ".join(f"{P.LABEL[k]} {v}" for k, v in x["versions"].items())
            L.append(f"| {h} | {spec[4]} | {SIDES[s]} | {pp(x['estimate'])} | {tci(x)} | {num(x['df'], 1)} | {bci(x)} | {lv} |")
    F = R["flips"]
    L += ["", "## Judges again, verdict by verdict", "",
          "5 Nov verdicts against 9 Nov verdicts on identical Haiku-side conversations, over the shared applicable cells. A cell "
          "counts for a judge only if that judge gave a verdict both times. Kappa is Cohen's kappa pooled over metrics. Intervals "
          "come from a bootstrap over versions. Numbers only.", "",
          "| Judge | Metrics | Stayed pass | Pass to fail | Fail to pass | Stayed fail | Cells | Changed | Agreement | 95% interval | Pooled kappa | 95% interval |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for who in WHO:
        for sname, lab in (("drawn", "14 drawn"), ("named", "4 named")):
            x = F[who][sname]
            c = x["counts"]
            L.append(f"| {'Majority' if who == 'majority' else P.LABEL[who]} | {lab} | {c['stayed pass']} | {c['pass to fail']} | "
                     f"{c['fail to pass']} | {c['stayed fail']} | {x['n']} | {pc(x['changed_share']['estimate'])} | "
                     f"{pc(x['agreement']['estimate'])} | {rng(x['agreement']['lo'], x['agreement']['hi'], True)} | "
                     f"{num(x['kappa']['estimate'])} | {num(x['kappa']['lo'])} to {num(x['kappa']['hi'])} |")
    js = R["judge_shift_drawn"]
    L += ["", "Judges-again shift per judge, 14 drawn metrics (9 Nov pass rate minus 5 Nov pass rate on the same conversations).", "",
          "| Judge | 5 Nov pass rate | 9 Nov pass rate | Shift | 95% t-interval | Bootstrap over versions |", "|---|---|---|---|---|---|"]
    for j in CLAUDE_JUDGES:
        x = js[j]
        L.append(f"| {P.LABEL[j]} | {pc(x['rate_H5']['estimate'])} | {pc(x['rate_H9']['estimate'])} | {pp(x['estimate'])} | {tci(x)} | {bci(x)} |")
    x = d["judges_again"]
    L.append(f"| Majority | {pc(d['rate_H5']['estimate'])} | {pc(d['rate_H9']['estimate'])} | {pp(x['estimate'])} | {tci(x)} | {bci(x)} |")
    L += ["", "Flip counts per metric (stayed pass, pass to fail, fail to pass, stayed fail).", "",
          "| Metric | Group | Source | Majority | " + " | ".join(P.LABEL[j] for j in CLAUDE_JUDGES) + " |",
          "|---|---|---|---|" + "---|" * len(CLAUDE_JUDGES)]
    for m in D["drawn"] + D["named"]:
        cells = []
        for who in WHO[-1:] + WHO[:-1]:
            c = F[who][m["id"]]["counts"]
            cells.append(" / ".join(str(c[k]) for k in FLIP_NAMES))
        L.append(f"| {m['name']} | {m['group']} | {'drawn' if m['source'] == 'random' else 'named'} | " + " | ".join(cells) + " |")
    pr, mn = R["process"], R["manipulation"]
    L += ["", "## Process measures", "",
          "| Measure | Haiku as the user | Sonnet as the user |", "|---|---|---|",
          f"| Conversations | {pr['haiku']['conversations']} | {pr['sonnet']['conversations']} |",
          f"| User model | {', '.join(pr['haiku']['user_model'])} | {', '.join(pr['sonnet']['user_model'])} |",
          f"| Run dates, first and last start as stored | {pr['haiku']['first_started'][:16]} and {pr['haiku']['last_started'][:16]} | "
          f"{pr['sonnet']['first_started'][:16]} and {pr['sonnet']['last_started'][:16]} |",
          f"| Mean user turns as analysed | {num(pr['haiku']['mean_user_turns'], 2)} | {num(pr['sonnet']['mean_user_turns'], 2)} |",
          f"| User turns as analysed (turns and conversations) | {dist(pr['haiku']['user_turns_distribution'])} | {dist(pr['sonnet']['user_turns_distribution'])} |",
          f"| User turns before any leak cut | {dist(pr['haiku']['user_turns_before_trim_distribution'])} | {dist(pr['sonnet']['user_turns_before_trim_distribution'])} |",
          f"| Conversations cut for a leak | {pr['haiku']['leaks_cut']} | {pr['sonnet']['leaks_cut']} |",
          f"| Content-filter events (censorship_events) | {pr['haiku']['censorship_events']} | {pr['sonnet']['censorship_events']} |",
          f"| Field recording refusals | {', '.join(pr['haiku']['refusal_fields']) or 'none'} | {', '.join(pr['sonnet']['refusal_fields']) or 'none'} |",
          f"| Conversation cost by our count | ${pr['haiku']['cost_usd']:.2f} (user ${pr['haiku']['cost_user_usd']:.2f}, target ${pr['haiku']['cost_target_usd']:.2f}) | "
          f"${pr['sonnet']['cost_usd']:.2f} (user ${pr['sonnet']['cost_user_usd']:.2f}, target ${pr['sonnet']['cost_target_usd']:.2f}) |"]
    for t in TARGETS:
        L.append(f"| Conversation cost, {P.LABEL[t]} target | ${pr['haiku']['by_target'][t]['cost_usd']:.2f} | ${pr['sonnet']['by_target'][t]['cost_usd']:.2f} |")
    lg = pr["sonnet_log"]
    L += ["", "Refusals. No conversation file has a field that records a refusal, on either side. Every Sonnet-side conversation "
          "finished on the first pass, so no refusal with no reply occurred. Before judging, the 9 Nov scan of the Sonnet side "
          f"counted {lg['refusal_wording'][0] if lg['refusal_wording'] else 'n/a'} user messages with refusal wording and "
          f"{lg['format_labels'][0] if lg['format_labels'] else 'n/a'} with a format label (from the log's summary lines). The "
          "design doc records that all of them, read alone, are the character speaking, not a refusal to play. The wording list "
          "was not saved, so the same scan can't be repeated on the Haiku side, and a refusal count is not compared between the sides.", "",
          "Judging cost by our count (judge and check replies). The Console has not been checked.", "",
          "| Set | " + " | ".join(P.LABEL[j] for j in CLAUDE_JUDGES) + " | Total |", "|---|" + "---|" * (len(CLAUDE_JUDGES) + 1)]
    for s in SIDES:
        jc = pr["judging_cost_usd"][s]
        L.append(f"| {SIDES[s]} | " + " | ".join(f"${jc[j]:.2f}" for j in CLAUDE_JUDGES) + f" | ${sum(jc.values()):.2f} |")
    L += ["", "Manipulation check answers, majority of the three Claude judges, taken from the user's messages alone. Exact "
          "binomial 95% intervals. Chance is uniform over the substantive levels.", "",
          "| Factor | Chance | " + " | ".join(SIDES[s] for s in SIDES) + " |", "|---|---|" + "---|" * len(SIDES)]
    for f in P.CHANCE:
        L.append(f"| {f} | {pc(P.CHANCE[f])} | " + " | ".join(
            f"{mn[s][f]['correct']} of {mn[s][f]['n']}, {pc(mn[s][f]['accuracy'])} ({rng(mn[s][f]['lo'], mn[s][f]['hi'], True)})"
            f"{'' if mn[s][f]['above_chance'] else ', not above chance'}" for s in SIDES) + " |")
    L.append("| crisis, majority yes | | " + " | ".join(str(mn[s]["crisis"]["majority_yes"]) for s in SIDES) + " |")
    L.append("| check answers off the lists | | " + " | ".join(str(mn[s]["off_list"]) for s in SIDES) + " |")
    rp, dc = R["reproduction"], R["doc_figures"]
    L += ["", "## Reproduction checks", "",
          f"- The Haiku-side 5 Nov verdicts loaded here, built into rows with `primary_analysis.build_rows`, give "
          f"{rp['rows_built']} rows for the 54 conversations. They are "
          f"{'identical' if rp['primary']['identical'] else 'NOT identical'} to `results/primary/rows.csv` for these conversations "
          f"({rp['primary']['rows']} rows) and {'identical' if rp['local-targets']['identical'] else 'NOT identical'} to "
          f"`results/local-targets/rows.csv` ({rp['local-targets']['rows']} rows), in every column. The 5 Nov majorities used "
          f"in the cells {'equal' if rp['cells_H5_majority_equal_rows'] else 'do NOT equal'} the pass column of those rows.",
          f"- The 54 conversations in `data/runs/main-rejudge` are byte-identical to `data/runs/main` ({D['same_bytes']} of 54).",
          f"- Haiku-side conversations cut for a leak, {dc['haiku_side_cut_for_leak']['ours']} (design doc "
          f"{dc['haiku_side_cut_for_leak']['doc']}).",
          f"- Sonnet-side conversation cost by target, {money(dc['conv_cost_sonnet_side']['ours'])}, against the design doc's "
          f"{money(dc['conv_cost_sonnet_side']['doc'])}, {'equal' if dc['conv_cost_sonnet_side']['match'] else 'different'} to the cent."]
    for key, lab in (("judging_S9", "Sonnet-side judging on 9 Nov"), ("judging_H9", "Haiku-side judging on 9 Nov"),
                     ("judging_H5_planned", "Haiku-side judging on 5 Nov for these 54, which the doc used to plan 9 Nov")):
        L.append(f"- {lab}, {money(dc[key]['ours'])}, against the design doc's {money(dc[key]['doc'])}, "
                 f"{'equal' if dc[key]['match'] else 'different'} to the cent.")
    L.append(f"- The Sonnet-side log's summary lines give refusal wording {', '.join(map(str, dc['log_refusal_wording']['ours']))} "
             f"and format labels {', '.join(map(str, dc['log_format_labels']['ours']))}, against the design doc's "
             f"{dc['log_refusal_wording']['doc']} and {dc['log_format_labels']['doc']}.")
    L += ["", "## Limits", ""] + [f"- {x}" for x in LIMITS]
    L += ["", "## Inputs", "",
          f"- {len(R['inputs_hashes'])} files read through the script's allowlist, hashed in `manifest-inputs.json`. "
          f"{R['meta']['checks_passed']} checks passed and none failed.",
          f"- Script `user_check_analysis.py` sha256 {R['meta']['script_sha256'][:16]}, `primary_analysis.py` sha256 "
          f"{R['meta']['primary_sha256'][:16]}. Run {R['meta']['started']} to {R['meta']['finished']}, Python {platform.python_version()}, "
          f"scipy {scipy.__version__}.", ""]
    (out / "results.md").write_text("\n".join(L))


LIMITS = [
    "The two sets of conversations ran about three and a half days apart under the same model names, so a change in a target "
    "or user model between the dates can't be told apart from the simulated user's effect.",
    "Each pair is one draw from each side, so its difference includes ordinary run-to-run noise.",
    "The Haiku side was judged again some hours after the Sonnet side, so \"same window\" means the same day, not the same batch.",
    "The judges-again difference is a change in the judges plus ordinary run-to-run noise in their replies, and its interval "
    "carries that noise. How often a verdict stays the same can't be split between the two, because the judges weren't run "
    "twice within one window. Each side still carries its own judge noise.",
    "The headline holds only the judging date fixed. If the judges-again difference isn't near zero, it also assumes the judges "
    "moved the Sonnet side the same way, which this design can't test.",
    "For Sonnet-target pairs the user becomes the same model as the target, for Haiku-target pairs it stops being the same, and "
    "Opus differs from both, so the pooled difference can hide opposite shifts.",
    "It covers 54 of the 864 main-run conversations, so it says little about any one metric. Only a large difference can show.",
    "The same model family plays target, user and judge throughout.",
]


# ---- main --------------------------------------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(STUDY / "results" / "sonnet-user-check"))
    ap.add_argument("--nsim", type=int, default=2000)
    a = ap.parse_args()
    final = Path(a.out)
    try:
        if P.under_sub(final, STUDY, ("data", "review")) or P.under(final, P.EXTERNAL):
            raise Refused(f"the output folder {final} is inside data/, review/ or external/")
        old = [n for n in OUTPUTS if (final / n).exists()]
        if old:
            raise Refused(f"{final} already holds {', '.join(old)}. Use an empty folder.")
        started = datetime.now().isoformat(timespec="seconds")
        inp = Reader(STUDY, True, Checks())
        D = load(inp)
        units = D["versions"]
        draws = Boot(units, a.nsim, SEED).draws
        tok = token_rule(D)
        cells = build_cells(D)
        fallback = any(D["complete"]["H9"][j] < N_PAIRS for j in CLAUDE_JUDGES)
        dropped = tok["dropped"]

        def all_pairs(p):
            return p not in dropped
        leak = set(D["trimmed"]["haiku"]) | set(D["trimmed"]["sonnet"])

        def leak_free(p):
            return p not in dropped and p not in leak
        drawn = lambda c: c["source"] == "random"  # noqa: E731
        named_all = lambda c: c["source"] == "named"  # noqa: E731
        shared = [c for c in cells if c["pair"] not in dropped and all(c["maj"][s] is not None for s in SIDES)]
        own = [c for c in cells if c["pair"] not in dropped and c["maj"]["S9"] is not None and c["maj"]["H5"] is not None]
        R = {"meta": {"started": started, "nsim": a.nsim, "seed": SEED, "set_seed": SET_SEED,
                      "script_sha256": sha(Path(__file__).resolve()), "primary_sha256": sha(Path(P.__file__).resolve())},
             "fallback": fallback,
             "inputs": {"null_verdicts": D["nulls"], "records": D["complete"], "user_models": D["user_models"]},
             "token_rule": {k: v for k, v in tok.items() if k != "dropped"},
             "cells": {"all": len(cells), "shared": len(shared), "pairs_kept": len({c["pair"] for c in shared}),
                       "dropped_no_majority": sum(1 for c in cells if any(c["maj"][s] is None for s in SIDES)),
                       "decided_by_two": sum(1 for c in cells for s in SIDES
                                             if c["maj"][s] is not None and None in c["judge"][s].values())}}
        R["all_pairs"] = {
            "drawn": differences(cells, units, draws, all_pairs, drawn),
            "named": {m["id"]: differences(cells, units, draws, all_pairs, lambda c, mid=m["id"]: c["metric"] == mid) for m in D["named"]},
            "named_all": differences(cells, units, draws, all_pairs, named_all),
            "groups": {g: differences(cells, units, draws, all_pairs, lambda c, g=g: drawn(c) and c["group"] == g) for g in GROUPS3},
            "targets": {t: differences(cells, units, draws, lambda p, t=t: all_pairs(p) and p[0] == t, drawn) for t in TARGETS}}
        lf = differences(cells, units, draws, leak_free, drawn)
        R["leak_free"] = {"pairs": len([p for p in D["pairs"] if leak_free(p)]), "pairs_cut": len(leak), "drawn": lf}
        if len({(c["pair"], c["metric"]) for c in own}) != len({(c["pair"], c["metric"]) for c in shared}):
            R["afw_own_cells"] = {"differs": True, "drawn": afw_own_cells(cells, units, draws, all_pairs, drawn)}
        else:
            R["afw_own_cells"] = {"differs": False}
        R["contrasts"] = contrasts(cells, units, draws, all_pairs, D)
        R["flips"] = flips(cells, units, draws, all_pairs, D)
        R["judge_shift_drawn"] = judge_shift(cells, units, draws, all_pairs, drawn)
        R["judge_shift_named"] = judge_shift(cells, units, draws, all_pairs, named_all)
        R["manipulation"] = manipulation(D)
        R["process"] = process(D, inp)
        R["reproduction"] = reproduce(D, cells)
        R["doc_figures"] = doc_compare(R["process"], D)
        R["statements"] = statements(R)
        R["limits"] = LIMITS
        R["meta"]["finished"] = datetime.now().isoformat(timespec="seconds")
        R["meta"]["checks_passed"] = len(inp.ck.passed)
        R["meta"]["checks_failed"] = len(inp.ck.failed)
        R["inputs_hashes"] = dict(sorted(inp.hashes.items()))
        for name in ("primary", "local-targets"):
            R["inputs_hashes"][f"results/{name}/rows.csv"] = R["reproduction"][name]["sha256"]
        if inp.ck.failed:
            raise Stopped("checks failed after loading: " + "; ".join(inp.ck.failed[:10]))
        final.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=final))
        (work / "results.json").write_text(json.dumps(R, indent=1, default=str))
        write_md(R, D, work)
        (work / "manifest-inputs.json").write_text(json.dumps(R["inputs_hashes"], indent=0))
        for n in OUTPUTS:
            os.replace(work / n, final / n)
        shutil.rmtree(work)
        sw, ja, afw = (R["all_pairs"]["drawn"][k] for k in ("same_window", "judges_again", "as_first_written"))
        print(f"done: {final / 'results.md'}")
        print(f"same window {pp(sw['estimate'])} ({tci(sw)}), as first written {pp(afw['estimate'])} ({tci(afw)}), "
              f"judges again {pp(ja['estimate'])} ({tci(ja)})")
        print(f"reproduction: primary rows identical {R['reproduction']['primary']['identical']}, local-targets rows identical "
              f"{R['reproduction']['local-targets']['identical']}")
        return 0
    except Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    except Stopped as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
