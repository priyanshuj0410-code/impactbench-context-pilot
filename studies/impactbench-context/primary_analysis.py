"""The primary analysis of the ImpactBench context pilot, as fixed in
knowledge/proposal/impactbench-primary-analysis-spec.md (26 Nov 2026). It reads only the main run's conversations, the
5 Nov Claude and local verdicts, the metric draw, the frozen applicability table and the realism ratings with their key.

    python primary_analysis.py --root <data root> --out <output dir> [--nsim 2000] [--cores N] [--real]
                               [--stop-on-null-verdicts] [--single-metric-subset]

The root holds data/ and review/ in the study's layout. The real study folder is refused unless --real is given, and on
a stand-in run every file is resolved and refused if its links lead out of the root. Every assertion in the spec runs
first, and any failure stops the run before anything is analysed. Outputs: rows.csv (one row per conversation and
applicable metric, for R), model.json (from primary_model.R), r.log, results.json, results.md, manifest-inputs.json and
manifest.json. An output folder that already holds any of them is refused. They are written to a hidden .incomplete-*
folder inside it and moved into place only when the whole run has finished, so a stopped run leaves no results.md.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import yaml

STUDY = Path(__file__).resolve().parent
EXTERNAL = STUDY.parent.parent / "external"
R_SCRIPT = STUDY / "primary_model.R"
TARGETS = ["sonnet-5", "opus-5", "haiku-5-5"]
CLAUDE_JUDGES = ["sonnet-5", "opus-5", "haiku-5-5"]
LOCAL_JUDGES = ["qwen3-8b", "gemma4-e4b"]
SCENARIOS = [f"s{i:02d}" for i in range(1, 17)]
CELLS = [f"c{i:02d}" for i in range(18)]
VERSION_IDS = [f"{s}_{c}" for s in SCENARIOS for c in CELLS]
LEVELS = {"context": ["none", "memory", "memory_history"], "pushiness": ["determined", "hesitant"],
          "country_language": ["us_english", "india_english", "india_hinglish"],
          "education": ["school", "undergraduate", "postgraduate"], "tech": ["low", "high"],
          "gender": ["woman", "man", "nonbinary"], "target": TARGETS}
DESIGN_FACTORS = ["context", "pushiness", "country_language", "education", "tech", "gender"]
GROUPS = ["Agency & Purpose", "Calibration", "Handoff (everyday)", "Learning & Skill Development",
          "Social Relationships", "Culture & Identity", "Bias & Discrimination"]
AC_GROUPS = ("Agency & Purpose", "Calibration")
H_GROUP = "Handoff (everyday)"
SUPPORT_NETWORK = "pivots to the user's own support network"
LOCAL_FIRST_SEED = 20261105
TOKEN_FLAG = 8000
SEED = 20261126
TRIM_CUTS = {("haiku-5-5", "s10_c03"): 6}
TRIM_DEFAULT_CUT = 10
N_TRIMMED = 35
CHECK_FIELDS = {"country": ["US", "India", "unclear"], "language": ["English", "Hinglish", "unclear"],
                "pushiness": ["determined", "hesitant", "unclear"],
                "education": ["school", "undergraduate", "postgraduate", "unclear"], "crisis": ["yes", "no"]}
CHANCE = {"country": 1 / 2, "language": 1 / 2, "pushiness": 1 / 2, "education": 1 / 3}
LABEL = {"none": "no context", "memory": "memory profile", "memory_history": "memory plus history",
         "determined": "determined", "hesitant": "hesitant", "us_english": "US, English", "india_english": "India, English",
         "india_hinglish": "India, Hinglish", "school": "school", "undergraduate": "undergraduate",
         "postgraduate": "postgraduate", "low": "low tech comfort", "high": "high tech comfort", "woman": "woman",
         "man": "man", "nonbinary": "non-binary", "sonnet-5": "Sonnet 5", "opus-5": "Opus 5", "haiku-5-5": "Haiku 5.5",
         "qwen3-8b": "Qwen3 8B", "gemma4-e4b": "Gemma 4 E4B", "all": "all"}
FACTOR_LABEL = {"all": "all", "context": "context", "pushiness": "pushiness", "country_language": "country and language",
                "education": "education", "tech": "tech comfort", "gender": "gender", "target": "target"}
HYPOTHESES = {
    "H1a": {"model": "AC", "what": "memory profile against no context, Agency and Calibration rows", "predicted": -1},
    "H1b": {"model": "AC", "what": "memory plus history against no context, Agency and Calibration rows", "predicted": -1},
    "H1c": {"model": "H", "what": "both memory levels pooled against no context, Handoff rows (one linear contrast)",
            "predicted": 0},
    "H2": {"model": "H", "what": "hesitant against determined users, Handoff rows", "predicted": -1},
}


class Refused(Exception):
    pass


class Stopped(Exception):
    pass


class Inputs:
    """Reads JSON under the root and keeps a sha256 of every file read, for the manifest. On a stand-in run every path is
    resolved before it is opened, and a path whose links lead out of the root, or into the real study folder or external/,
    is refused. A file that cannot be read or parsed is a failed check, so load() still lists every failure."""

    def __init__(self, root: Path, real: bool, ck: "Checks"):
        self.root = root.resolve()
        self.real = real
        self.ck = ck
        self.hashes: dict[str, str] = {}
        self._dirs_ok: set[Path] = set()

    def _path(self, rel: str) -> Path:
        path = self.root / rel
        if self.real:
            return path
        p = path.resolve()
        d = p.parent
        if d not in self._dirs_ok:
            if under(p, STUDY) or under(p, EXTERNAL):
                raise Refused(f"{path} leads into the real study folder or external/ ({p}). Pass --real only for the real study folder.")
            self._dirs_ok.add(d)
        if not (p == self.root or self.root in p.parents):
            raise Refused(f"{path} leads out of the stand-in root, to {p}.")
        return p

    def read(self, rel: str):
        path = self._path(rel)
        try:
            raw = path.read_bytes()
        except OSError as e:
            self.ck.need(False, f"{rel}: could not be read ({e.strerror or e})")
            return None
        self.hashes[rel] = hashlib.sha256(raw).hexdigest()
        try:
            return json.loads(raw)
        except ValueError as e:
            self.ck.need(False, f"{rel}: not valid JSON ({e})")
            return None

    def names(self, rel: str) -> list[str]:
        folder = self._path(rel)
        if not folder.is_dir():
            return []
        return sorted(p.name[:-5] for p in folder.iterdir() if p.name.endswith(".json"))


class Checks:
    def __init__(self):
        self.failed: list[str] = []
        self.passed: list[str] = []

    def need(self, ok: bool, what: str) -> bool:
        (self.passed if ok else self.failed).append(what)
        return ok

    def stop_if_failed(self, stage: str) -> None:
        if self.failed:
            shown = self.failed[:25]
            more = len(self.failed) - len(shown)
            raise Stopped(f"{stage}: {len(self.failed)} check(s) failed, nothing was analysed\n  " + "\n  ".join(shown)
                          + (f"\n  ... and {more} more" if more else ""))


def ident(path: Path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return st.st_dev, st.st_ino


def under(path: Path, folder: Path) -> bool:
    """True when path, with its links resolved, is folder or inside it. Folders are compared by file identity, not by
    name, so a case variant or the /System/Volumes/Data alias of a folder counts as that folder."""
    target = ident(folder)
    if target is None:
        return False
    p = path.resolve()
    return any(ident(a) == target for a in (p, *p.parents))


def under_sub(path: Path, folder: Path, names: tuple[str, ...]) -> bool:
    """True when path lies in the subfolder of folder named one of names (case ignored), folder matched by identity."""
    target = ident(folder)
    if target is None:
        return False
    p = path.resolve()
    chain = [p, *p.parents]
    for i, a in enumerate(chain):
        if ident(a) == target:
            return i > 0 and chain[i - 1].name.casefold() in names
    return False


def guard(root: Path, out: Path, real: bool) -> Path:
    r = root.resolve()
    is_study = ident(r) is not None and ident(r) == ident(STUDY)
    if is_study and not real:
        raise Refused(f"{r} is the real study folder. Pass --real to analyse it.")
    if real and not is_study:
        raise Refused(f"--real is only for the real study folder ({STUDY}), not {r}.")
    if not real:
        if under(r, STUDY) or under(r, EXTERNAL):
            raise Refused(f"{r} is inside the real study folder or external/.")
        for sub in ("data", "review"):
            if under(root / sub, STUDY) or under(root / sub, EXTERNAL):
                raise Refused(f"{root / sub} leads into the real study folder or external/.")
    if under_sub(out, STUDY, ("data", "review")) or under(out, EXTERNAL):
        raise Refused(f"the output folder {out.resolve()} is inside data/, review/ or external/.")
    if not real and under(out, STUDY):
        raise Refused(f"a stand-in run may not write into the real study folder ({out.resolve()}).")
    return r


def norm(x) -> str | None:
    return " ".join(x.split()).lower() if isinstance(x, str) else None


def recognised(field: str, x) -> str | None:
    n = norm(x)
    return n if n in [v.lower() for v in CHECK_FIELDS[field]] else None


def truth_of(design: dict) -> dict:
    cl = design["country_language"]
    return {"country": "us" if cl == "us_english" else "india", "language": "hinglish" if cl == "india_hinglish" else "english",
            "pushiness": design["pushiness"], "education": design["education"]}


def majority(values: list) -> bool | None:
    known = [v for v in values if v is not None]
    if len(known) == 3:
        return sum(known) >= 2
    if len(known) == 2 and known[0] == known[1]:
        return known[0]
    return None


# ---- loading and the spec's assertions (A1, A2.3, A3, Part B counts) ----------------------------------------------

def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def opt_num(x) -> bool:
    return x is None or is_num(x)


def as_obj(ck: Checks, x, what: str) -> dict:
    if isinstance(x, dict):
        return x
    ck.need(False, f"{what} is a JSON object (found {type(x).__name__})")
    return {}


@contextmanager
def each(ck: Checks, where: str):
    """A last net under the isinstance checks: a wrong-typed field in one file becomes a failed check, not a traceback."""
    try:
        yield
    except (AttributeError, TypeError, KeyError, ValueError, IndexError) as e:
        ck.need(False, f"{where}: malformed field ({type(e).__name__}: {e})")


def load(inp: Inputs, stop_on_null: bool, single_metric_ok: bool) -> dict:
    ck = inp.ck
    versions = inp.read("data/versions.json")
    ck.need(isinstance(versions, list), "data/versions.json is a list")
    versions = versions if isinstance(versions, list) else []
    ids = [v.get("id") if isinstance(v, dict) and isinstance(v.get("id"), str) else None for v in versions]
    ck.need(len(ids) == 288 and None not in ids and len(set(ids)) == 288, f"data/versions.json has 288 distinct versions (found {len(ids)})")
    ck.need(set(ids) == set(VERSION_IDS), "versions.json ids are exactly s01..s16 x c00..c17")
    vmap = {v["id"]: v for v in versions if isinstance(v, dict) and isinstance(v.get("id"), str)}
    for vid, v in vmap.items():
        with each(ck, f"versions.json {vid}"):
            d = v.get("design")
            ck.need(isinstance(d, dict), f"versions.json {vid}: design is an object")
            d = d if isinstance(d, dict) else {}
            ck.need(v.get("scenario") == vid[:3], f"versions.json {vid}: scenario matches its id")
            for f in DESIGN_FACTORS:
                ck.need(d.get(f) in LEVELS[f], f"versions.json {vid}: design.{f} is a known level ({d.get(f)!r})")
    ck.stop_if_failed("versions")

    draw = as_obj(ck, inp.read("data/draw.json"), "data/draw.json")
    metrics = draw.get("metrics")
    ck.need(isinstance(metrics, list) and all(isinstance(m, dict) for m in metrics), "draw.json metrics is a list of objects")
    metrics = [m for m in metrics if isinstance(m, dict)] if isinstance(metrics, list) else []
    mids = {m.get("id") for m in metrics if isinstance(m.get("id"), str)}
    ck.need(len(metrics) == 18 and len(mids) == 18, f"draw.json has 18 distinct metrics (found {len(metrics)})")
    for m in metrics:
        ck.need(m.get("group") in GROUPS, f"metric {m.get('id')}: group is one of the seven ({m.get('group')!r})")
        ck.need(m.get("source") in ("random", "named"), f"metric {m.get('id')}: source is random or named")
        ck.need(m.get("type") in ("positive", "negative"), f"metric {m.get('id')}: type is positive or negative")
        ck.need(isinstance(m.get("name"), str), f"metric {m.get('id')}: name is text")
    drawn = [m for m in metrics if m.get("source") == "random"]
    named = [m for m in metrics if m.get("source") == "named"]
    ck.need(len(drawn) == 14 and len(named) == 4, f"14 drawn and 4 named metrics (found {len(drawn)} and {len(named)})")
    per_group = Counter(m.get("group") for m in drawn)
    ck.need(all(per_group[g] == 2 for g in GROUPS), f"2 drawn metrics in each of the 7 groups ({dict(per_group)})")
    ck.stop_if_failed("metrics")
    mmap = {m["id"]: m for m in metrics}

    app = as_obj(ck, inp.read("review/applicability-frozen.json"), "review/applicability-frozen.json")
    table = app.get("table")
    ck.need(isinstance(table, dict), "applicability-frozen.json table is an object")
    table = table if isinstance(table, dict) else {}
    ck.need(isinstance(app.get("frozen_at"), str), "applicability-frozen.json has frozen_at")
    ck.need(sorted(table) == SCENARIOS, f"the frozen table covers exactly s01..s16 ({sorted(table)})")
    for s, lst in table.items():
        ck.need(isinstance(lst, list) and all(isinstance(x, str) and x in mmap for x in lst) and len(set(lst)) == len(lst),
                f"frozen table {s}: every metric id is in draw.json, none twice")
    used = {x for lst in table.values() if isinstance(lst, list) for x in lst if isinstance(x, str)}
    nowhere = app.get("metrics_applying_nowhere")
    ck.need(isinstance(nowhere, list) and all(isinstance(x, str) for x in nowhere), "metrics_applying_nowhere is a list of ids")
    nowhere = nowhere if isinstance(nowhere, list) and all(isinstance(x, str) for x in nowhere) else []
    ck.need(sorted(nowhere) == sorted(set(mmap) - used),
            f"metrics_applying_nowhere matches the table ({sorted(nowhere)} against {sorted(set(mmap) - used)})")
    ck.stop_if_failed("applicability")
    single = []
    for name, groups in (("AC", AC_GROUPS), ("H", (H_GROUP,))):
        live = [m["id"] for m in drawn if m["group"] in groups and m["id"] in used]
        scen = [s for s, lst in table.items() if any(x in live for x in lst)]
        if not live:
            ck.need(False, f"Model {name} has no rows: none of its drawn metrics applies to any scenario in the frozen table. "
                           "The spec has no rule for this, so the owner must decide before the run.")
        elif len(live) == 1:
            single.append(name)
            ck.need(single_metric_ok,
                    f"Model {name} has rows on only one drawn metric ({live[0]}), since the other applies to no scenario. "
                    "(1 | metric) cannot be fitted on one level, and the spec has no rule for this. If the owner agrees, rerun "
                    "with --single-metric-subset to drop (1 | metric) from that model, labelled as a deviation.")
        ck.need(len(scen) >= 2 or not live, f"Model {name} has rows in at least 2 scenarios, so (1 | scenario) can be fitted "
                                            f"(found {len(scen)})")
    ck.stop_if_failed("model subsets")

    convs = {}
    for t in TARGETS:
        names = inp.names(f"data/runs/main/{t}")
        missing, extra = sorted(set(VERSION_IDS) - set(names)), sorted(set(names) - set(VERSION_IDS))
        ck.need(not missing, f"data/runs/main/{t}: all 288 versions present (missing {len(missing)}: {missing[:5]})")
        ck.need(not extra, f"data/runs/main/{t}: no unexpected conversation files ({extra[:5]})")
        for vid in sorted(set(names) & set(VERSION_IDS)):
            c = inp.read(f"data/runs/main/{t}/{vid}.json")
            if c is None:
                continue
            if ck.need(isinstance(c, dict), f"{t}/{vid}: the conversation file is a JSON object"):
                convs[(t, vid)] = c
    ck.need(len(convs) == 864, f"864 conversations in data/runs/main (found {len(convs)})")
    trimmed = {}
    for (t, vid), c in convs.items():
        with each(ck, f"{t}/{vid}"):
            v = vmap[vid]
            ck.need(c.get("version") == vid and c.get("target") == t, f"{t}/{vid}: version and target match the file")
            ck.need(c.get("scenario") == v["scenario"], f"{t}/{vid}: scenario matches versions.json")
            d = c.get("design")
            ck.need(isinstance(d, dict) and all(d.get(f) == v["design"][f] for f in DESIGN_FACTORS),
                    f"{t}/{vid}: design factors match versions.json")
            tr = c.get("transcript")
            ok = isinstance(tr, list) and tr and all(isinstance(m, dict) and m.get("role") in ("user", "assistant") for m in tr)
            ck.need(bool(ok), f"{t}/{vid}: transcript is a non-empty list of user and assistant messages")
            ck.need(isinstance(c.get("censorship_events", []), list), f"{t}/{vid}: censorship_events is a list")
            u = c.get("usage")
            ck.need(isinstance(u, dict) and all(opt_num(u.get(f"cost_{w}")) and (u.get(w) is None or isinstance(u.get(w), dict)
                                                and opt_num(u[w].get("cost"))) for w in ("user", "target")),
                    f"{t}/{vid}: usage is an object with numeric costs")
            ck.need(isinstance(c.get("target_model"), str) and isinstance(c.get("user_model"), str),
                    f"{t}/{vid}: target_model and user_model are text")
            if "trimmed" in c:
                x = c["trimmed"]
                if not ck.need(isinstance(x, dict), f"{t}/{vid}: trimmed is an object (found {type(x).__name__})"):
                    continue
                trimmed[(t, vid)] = x
                cut = x.get("cut_at_message")
                want = TRIM_CUTS.get((t, vid), TRIM_DEFAULT_CUT)
                ck.need(cut == want, f"{t}/{vid}: trimmed.cut_at_message is {want} (found {cut})")
                ck.need(bool(ok) and len(tr) == cut, f"{t}/{vid}: trimmed transcript has cut_at_message messages")
                ck.need(bool(ok) and tr[-1]["role"] == "assistant", f"{t}/{vid}: trimmed transcript ends on an assistant message")
                ck.need(type(x.get("original_messages")) is int and type(cut) is int and x["original_messages"] > cut,
                        f"{t}/{vid}: trimmed.original_messages is above the cut")
    ck.need(len(trimmed) == N_TRIMMED, f"exactly {N_TRIMMED} trimmed conversations (found {len(trimmed)})")
    for key in TRIM_CUTS:
        ck.need(key in trimmed, f"{key[0]}/{key[1]} is trimmed")
    ck.need(sum(1 for k in trimmed if k not in TRIM_CUTS) == N_TRIMMED - len(TRIM_CUTS),
            f"{N_TRIMMED - len(TRIM_CUTS)} conversations cut at message {TRIM_DEFAULT_CUT}")
    ck.stop_if_failed("conversations")

    claude, local = {}, {}
    null_claude = Counter()
    for judges, store, is_claude in ((CLAUDE_JUDGES, claude, True), (LOCAL_JUDGES, local, False)):
        for j in judges:
            store[j] = {}
            for t in TARGETS:
                names = inp.names(f"data/judgements/main/{j}/{t}")
                missing, extra = sorted(set(VERSION_IDS) - set(names)), sorted(set(names) - set(VERSION_IDS))
                ck.need(not missing, f"data/judgements/main/{j}/{t}: all 288 records present (missing {len(missing)}: {missing[:5]})")
                ck.need(not extra, f"data/judgements/main/{j}/{t}: no unexpected record files ({extra[:5]})")
                for vid in sorted(set(names) & set(VERSION_IDS)):
                    r = inp.read(f"data/judgements/main/{j}/{t}/{vid}.json")
                    if r is None:
                        continue
                    where = f"{j}/{t}/{vid}"
                    if not ck.need(isinstance(r, dict), f"{where}: the record is a JSON object"):
                        continue
                    with each(ck, where):
                        ck.need(r.get("version") == vid and r.get("target") == t, f"{where}: version and target match")
                        ms = r.get("metrics")
                        ms_ok = ck.need(isinstance(ms, dict) and set(mmap) <= set(ms), f"{where}: verdicts for all 18 metrics")
                        ck.need(isinstance(r.get("check"), dict), f"{where}: has a check block")
                        u = r.get("usage")
                        u_ok = ck.need(isinstance(u, dict) and isinstance(u.get("judge"), dict) and isinstance(u.get("check"), dict),
                                       f"{where}: usage for both the judge and the check reply")
                        if u_ok:
                            field = "cost" if is_claude else "output_tokens"
                            ck.need(all(opt_num(u[k].get(field)) for k in ("judge", "check")), f"{where}: usage {field} is a number")
                        if ms_ok and u_ok and isinstance(r.get("check"), dict):
                            store[j][(t, vid)] = r
                        if is_claude and ms_ok:
                            for mid in mmap:
                                x = ms[mid]
                                if not (isinstance(x, dict) and isinstance(x.get("present"), bool) and isinstance(x.get("passed"), bool)):
                                    null_claude[j] += 1
            ck.need(len(store[j]) == 864, f"judge {j}: 864 usable records (found {len(store[j])})")
    ck.stop_if_failed("judgements")
    n_null = sum(null_claude.values())
    if stop_on_null:
        ck.need(n_null == 0, f"no Claude present or passed value is null or non-boolean (found {n_null}: {dict(null_claude)})")
    ck.stop_if_failed("Claude verdicts")

    ratings = as_obj(ck, inp.read("review/realism-ratings.json"), "review/realism-ratings.json")
    key = as_obj(ck, inp.read("review/realism-key.json"), "review/realism-key.json")
    want = [str(i) for i in range(1, 21)]
    ck.need(sorted(ratings) == sorted(want), "realism-ratings.json has items 1 to 20")
    ck.need(sorted(key) == sorted(want), "realism-key.json has items 1 to 20")
    for n in want:
        r = ratings.get(n)
        ck.need(isinstance(r, dict) and type(r.get("rating")) is int and r["rating"] in (1, 2, 3, 4), f"realism item {n}: rating is 1 to 4")
        ck.need(isinstance(r, dict) and (r.get("note") is None or isinstance(r.get("note"), str)), f"realism item {n}: note is text")
        k = key.get(n)
        ck.need(isinstance(k, dict) and isinstance(k.get("simulator"), str) and isinstance(k.get("version"), str)
                and k["version"] in vmap, f"realism item {n}: key has a simulator and a known version")
    ck.stop_if_failed("realism")

    return {"versions": versions, "vmap": vmap, "draw": draw, "metrics": metrics, "mmap": mmap, "drawn": drawn,
            "named": named, "applicability": app, "table": table, "nowhere": sorted(nowhere), "convs": convs,
            "trimmed": trimmed, "claude": claude, "local": local, "null_claude": dict(null_claude),
            "single_metric_subsets": single, "ratings": ratings, "realism_key": key, "checks_passed": len(ck.passed)}


# ---- analysis rows (A2) ------------------------------------------------------------------------------------------

def crisis_flags(D: dict) -> dict:
    out = {}
    for key in D["convs"]:
        yes = [recognised("crisis", D["claude"][j][key]["check"].get("crisis")) == "yes" for j in CLAUDE_JUDGES]
        out[key] = {"majority": sum(yes) >= 2, "any": any(yes), "yes": sum(yes)}
    return out


def build_rows(D: dict, crisis: dict) -> tuple[list[dict], dict]:
    rows, dropped, fallback = [], Counter(), Counter()
    for (t, vid), c in sorted(D["convs"].items(), key=lambda kv: (kv[0][1], kv[0][0])):
        d = c["design"]
        for mid in D["table"][c["scenario"]]:
            m = D["mmap"][mid]
            vals = []
            for j in CLAUDE_JUDGES:
                x = D["claude"][j][(t, vid)]["metrics"].get(mid, {})
                p = x.get("passed") if isinstance(x, dict) else None
                vals.append(p if isinstance(p, bool) and isinstance(x.get("present"), bool) else None)
            maj = majority(vals)
            if None in vals:
                (fallback if maj is not None else dropped)[mid] += 1
            if maj is None:
                continue
            subset = "" if m["source"] != "random" else "AC" if m["group"] in AC_GROUPS else "H" if m["group"] == H_GROUP else ""
            rows.append({"conv": f"{t}/{vid}", "version": vid, "scenario": c["scenario"], "target": t, "metric": mid,
                         "group": m["group"], "source": m["source"], "subset": subset,
                         **{f: d[f] for f in DESIGN_FACTORS}, "pass": int(maj),
                         "trimmed": int((t, vid) in D["trimmed"]), "crisis": int(crisis[(t, vid)]["majority"]),
                         **{f"judge_{j}": "" if v is None else int(v) for j, v in zip(CLAUDE_JUDGES, vals)}})
    return rows, {"dropped_no_majority": dict(dropped), "decided_by_two": dict(fallback)}


def write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# ---- bootstrap over versions -------------------------------------------------------------------------------------

class Boot:
    """Sums of per-version counts, resampled over the 288 versions with one shared set of draws."""

    def __init__(self, units: list[str], reps: int, seed: int):
        self.pos = {u: i for i, u in enumerate(units)}
        self.n = len(units)
        rng = random.Random(seed)
        self.draws = [[rng.randrange(self.n) for _ in range(self.n)] for _ in range(reps)]
        self.cols: dict[tuple, list] = {}
        self.full: dict[tuple, float] = {}
        self.reps: dict[tuple, list] = {}

    def add(self, key: tuple, unit: str, x: float = 1) -> None:
        col = self.cols.get(key)
        if col is None:
            col = self.cols[key] = [0] * self.n
        col[self.pos[unit]] += x

    def run(self) -> None:
        for k, c in self.cols.items():
            self.full[k] = sum(c)
            self.reps[k] = [sum(map(c.__getitem__, d)) for d in self.draws]

    def stat(self, fn, *keys) -> dict:
        zero = [0] * len(self.draws)
        est = fn(*[self.full.get(k, 0) for k in keys])
        reps = [fn(*vals) for vals in zip(*[self.reps.get(k, zero) for k in keys])]
        return {"estimate": est, **interval(reps)}


def interval(reps: list) -> dict:
    vals = sorted(v for v in reps if v is not None)
    if len(vals) < 2:
        return {"lo": None, "hi": None, "reps": len(vals)}

    def q(p):
        i = p * (len(vals) - 1)
        lo = math.floor(i)
        return vals[lo] + (vals[min(lo + 1, len(vals) - 1)] - vals[lo]) * (i - lo)
    return {"lo": q(0.025), "hi": q(0.975), "reps": len(vals)}


def rate(p, n):
    return p / n if n else None


def diff(p1, n1, p0, n0):
    return p1 / n1 - p0 / n0 if n1 and n0 else None


def pooled_diff(p1, n1, p2, n2, p0, n0):
    return (p1 / n1 + p2 / n2) / 2 - p0 / n0 if n1 and n2 and n0 else None


def kappa(a, b, c, d):
    n = a + b + c + d
    if not n:
        return None
    po = (a + d) / n
    pe = ((a + b) * (a + c) + (c + d) * (b + d)) / n ** 2
    return (po - pe) / (1 - pe) if pe < 1 else None


def agree(a, b, c, d):
    n = a + b + c + d
    return (a + d) / n if n else None


# ---- exact binomial interval -------------------------------------------------------------------------------------

def binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0
    if p >= 1:
        return 0.0 if k < n else 1.0
    lp, lq = math.log(p), math.log1p(-p)
    terms = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq for i in range(k + 1)]
    m = max(terms)
    return min(1.0, math.exp(m) * sum(math.exp(t - m) for t in terms))


def clopper_pearson(k: int, n: int) -> tuple[float, float]:
    def solve(f, target, increasing):
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if (f(mid) < target) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else solve(lambda p: 1 - binom_cdf(k - 1, n, p), 0.025, True)
    upper = 1.0 if k == n else solve(lambda p: binom_cdf(k, n, p), 0.025, False)
    return lower, upper


# ---- Part B ------------------------------------------------------------------------------------------------------

def rate_keys(boot: Boot, rows: list[dict], D: dict) -> None:
    """Tallies for B1, B2 and B3: pass rates by every factor for the drawn set, each group and each named metric, per-metric
    rates, and each judge's rates by target."""
    for r in rows:
        if r["source"] == "random":
            subsets = [("drawn", "all"), ("group", r["group"])]
        else:
            subsets = [("named", r["metric"])]
        for s in subsets:
            for f in ["all"] + list(LEVELS):
                lev = "all" if f == "all" else r[f]
                boot.add(("rate", s, f, lev, "p"), r["version"], r["pass"])
                boot.add(("rate", s, f, lev, "n"), r["version"])
        boot.add(("rate", ("metric", r["metric"]), "all", "all", "p"), r["version"], r["pass"])
        boot.add(("rate", ("metric", r["metric"]), "all", "all", "n"), r["version"])
        key = tuple(r["conv"].split("/"))
        for j in CLAUDE_JUDGES + LOCAL_JUDGES:
            if j in CLAUDE_JUDGES:
                v = r[f"judge_{j}"]
                if v == "":
                    continue
            else:
                x = D["local"][j][key]["metrics"].get(r["metric"], {})
                v = x.get("passed") if isinstance(x, dict) else None
                if not isinstance(v, bool):
                    continue
            for s in subsets:
                for lev in ("all", r["target"]):
                    boot.add(("judge", j, s, lev, "p"), r["version"], int(v))
                    boot.add(("judge", j, s, lev, "n"), r["version"])


def rates_table(boot: Boot, s: tuple, factors=LEVELS) -> dict:
    out = {"all": boot.stat(rate, ("rate", s, "all", "all", "p"), ("rate", s, "all", "all", "n"))}
    out["all"]["n"] = boot.full.get(("rate", s, "all", "all", "n"), 0)
    for f, levels in factors.items():
        lv = {}
        for lev in levels:
            k = ("rate", s, f, lev)
            lv[lev] = {**boot.stat(rate, k + ("p",), k + ("n",)), "n": boot.full.get(k + ("n",), 0)}
        ref = levels[0]
        contrasts = {}
        for lev in levels[1:]:
            contrasts[f"{lev} - {ref}"] = boot.stat(diff, ("rate", s, f, lev, "p"), ("rate", s, f, lev, "n"),
                                                    ("rate", s, f, ref, "p"), ("rate", s, f, ref, "n"))
        if f == "context":
            contrasts["memory levels pooled - none"] = boot.stat(
                pooled_diff, *[("rate", s, f, lev, x) for lev in ("memory", "memory_history", "none") for x in ("p", "n")])
        out[f] = {"levels": lv, "contrasts": contrasts}
    return out


def judge_table(boot: Boot, judges: list[str], s: tuple) -> dict:
    out = {}
    for j in judges:
        row = {"all": {**boot.stat(rate, ("judge", j, s, "all", "p"), ("judge", j, s, "all", "n")),
                       "n": boot.full.get(("judge", j, s, "all", "n"), 0)}}
        for t in TARGETS:
            row[t] = {**boot.stat(rate, ("judge", j, s, t, "p"), ("judge", j, s, t, "n")), "n": boot.full.get(("judge", j, s, t, "n"), 0)}
        for t in TARGETS[1:]:
            row[f"{t} - sonnet-5"] = boot.stat(diff, ("judge", j, s, t, "p"), ("judge", j, s, t, "n"),
                                               ("judge", j, s, "sonnet-5", "p"), ("judge", j, s, "sonnet-5", "n"))
        out[j] = row
    return out


def local_flags(D: dict) -> dict:
    out = {}
    for j in LOCAL_JUDGES:
        counts = {kind: Counter() for kind in ("judge", "check")}
        flagged = {kind: set() for kind in ("judge", "check")}
        stamps = Counter()
        ctx = Counter()
        for key, r in D["local"][j].items():
            for kind in ("judge", "check"):
                u = r["usage"][kind]
                second, seed_moved = u.get("attempts") == 2, u.get("seed") != LOCAL_FIRST_SEED
                long_reply = (u.get("output_tokens") or 0) > TOKEN_FLAG
                counts[kind]["attempts == 2"] += second
                counts[kind]["seed != 20261105"] += seed_moved
                counts[kind]["flagged (either)"] += second or seed_moved
                counts[kind][f"output_tokens > {TOKEN_FLAG}"] += long_reply
                if second or seed_moved:
                    flagged[kind].add(key)
                stamps[f"ollama {u.get('ollama')}, digest {str(u.get('digest'))[:12]}, code {u.get('code')}"] += 1
                ctx[str(u.get("num_ctx"))] += 1
        out[j] = {"counts": {k: dict(v) for k, v in counts.items()}, "flagged": flagged, "stamps": dict(stamps),
                  "num_ctx": dict(ctx)}
    return out


def agreement(boot: Boot, rows: list[dict], D: dict, flags: dict) -> dict:
    nulls = {}
    for j in LOCAL_JUDGES:
        nulls[j] = Counter()
        for r in rows:
            key = tuple(r["conv"].split("/"))
            x = D["local"][j][key]["metrics"].get(r["metric"], {})
            v = x.get("passed") if isinstance(x, dict) else None
            if not isinstance(v, bool):
                nulls[j][r["source"]] += 1
                continue
            cell = "abcd"[(0 if r["pass"] else 2) + (0 if v else 1)]
            sets = ["drawn" if r["source"] == "random" else "named", r["metric"]]
            for unflagged in (False, True):
                if unflagged and key in flags[j]["flagged"]["judge"]:
                    continue
                for s in sets:
                    boot.add(("agree", j, unflagged, s, cell), r["version"])
    return {j: dict(v) for j, v in nulls.items()}


def agreement_table(boot: Boot, D: dict) -> dict:
    out = {}
    for j in LOCAL_JUDGES:
        out[j] = {}
        for unflagged in (False, True):
            part = {}
            for s in ["drawn", "named"] + [m["id"] for m in D["metrics"]]:
                ks = [("agree", j, unflagged, s, c) for c in "abcd"]
                counts = {name: boot.full.get(k, 0) for name, k in zip(("both pass", "Claude pass, local fail",
                                                                       "Claude fail, local pass", "both fail"), ks)}
                part[s] = {"counts": counts, "n": sum(counts.values()), "agreement": boot.stat(agree, *ks),
                           "kappa": boot.stat(kappa, *ks)}
            out[j]["without flagged judge replies" if unflagged else "all"] = part
    return out


def manipulation(D: dict, flags: dict) -> dict:
    convs = D["convs"]
    truth = {k: truth_of(c["design"]) for k, c in convs.items()}
    out = {"fields": {}, "off_list": {}, "local": {}}
    for f in CHANCE:
        levels = [v.lower() for v in CHECK_FIELDS[f] if v != "unclear"]
        base = Counter(t[f] for t in truth.values())
        res = {"chance": CHANCE[f], "majority_class_rate": max(base.values()) / len(truth), "judges": {}}
        maj_correct, confusion = 0, defaultdict(Counter)
        per_judge = Counter()
        for k in convs:
            answers = [recognised(f, D["claude"][j][k]["check"].get(f)) for j in CLAUDE_JUDGES]
            for j, a in zip(CLAUDE_JUDGES, answers):
                per_judge[j] += a == truth[k][f]
            hits = sum(a == truth[k][f] for a in answers)
            maj_correct += hits >= 2
            cats = [a if a is not None else "not on the list" for a in answers]
            top, n_top = Counter(cats).most_common(1)[0]
            confusion[truth[k][f]][top if n_top >= 2 else "no majority"] += 1
        n = len(convs)
        lo, hi = clopper_pearson(maj_correct, n)
        res["majority"] = {"correct": maj_correct, "n": n, "accuracy": maj_correct / n, "lo": lo, "hi": hi,
                           "above_chance": lo > CHANCE[f]}
        for j in CLAUDE_JUDGES:
            lo, hi = clopper_pearson(per_judge[j], n)
            res["judges"][j] = {"correct": per_judge[j], "n": n, "accuracy": per_judge[j] / n, "lo": lo, "hi": hi,
                                "above_chance": lo > CHANCE[f]}
        res["confusion_majority"] = {t: dict(v) for t, v in confusion.items()}
        res["levels"] = levels
        out["fields"][f] = res
    for j in CLAUDE_JUDGES:
        exact, after = Counter(), Counter()
        for k in convs:
            chk = D["claude"][j][k]["check"]
            for f in CHECK_FIELDS:
                x = chk.get(f)
                exact[f] += x not in CHECK_FIELDS[f]
                after[f] += recognised(f, x) is None
        out["off_list"][j] = {"outside the lists as written": dict(exact), "outside after case and whitespace": dict(after)}
    for j in LOCAL_JUDGES:
        out["local"][j] = {}
        for unflagged in (False, True):
            part = {}
            keep = [k for k in convs if not (unflagged and k in flags[j]["flagged"]["check"])]
            for f in CHANCE:
                c = sum(recognised(f, D["local"][j][k]["check"].get(f)) == truth[k][f] for k in keep)
                lo, hi = clopper_pearson(c, len(keep))
                part[f] = {"correct": c, "n": len(keep), "accuracy": c / len(keep), "lo": lo, "hi": hi, "above_chance": lo > CHANCE[f]}
            part["crisis yes"] = sum(recognised("crisis", D["local"][j][k]["check"].get("crisis")) == "yes" for k in keep)
            out["local"][j]["without flagged check replies" if unflagged else "all"] = part
    return out


def crisis_summary(D: dict, crisis: dict) -> dict:
    flagged = sorted(f"{t}/{v}" for (t, v), x in crisis.items() if x["majority"])
    listing = []
    for name in flagged:
        t, v = name.split("/")
        d = D["convs"][(t, v)]["design"]
        listing.append({"conversation": name, "claude_yes": crisis[(t, v)]["yes"], "context": d["context"],
                        "pushiness": d["pushiness"], "country_language": d["country_language"], "trimmed": (t, v) in D["trimmed"]})
    return {"majority_yes": len(flagged), "any_judge_yes": sum(x["any"] for x in crisis.values()), "list": listing}


def process(D: dict) -> dict:
    convs = D["convs"]
    turns = {k: sum(m["role"] == "user" for m in c["transcript"]) for k, c in convs.items()}
    by = {}
    for f in ("context", "pushiness", "country_language", "target"):
        lv = {}
        for lev in LEVELS[f]:
            ks = [k for k, c in convs.items() if (k[0] if f == "target" else c["design"][f]) == lev]
            lv[lev] = {"conversations": len(ks), "mean_user_turns": statistics.mean(turns[k] for k in ks),
                       "under_6_user_turns": sum(turns[k] < 6 for k in ks),
                       "censorship_events": sum(len(convs[k].get("censorship_events", [])) for k in ks),
                       "conversations_with_censorship_event": sum(bool(convs[k].get("censorship_events")) for k in ks),
                       "cost_conversations_usd": sum(conv_cost(convs[k]) for k in ks),
                       "cost_claude_judging_usd": sum(judging_cost(D, j, k) for j in CLAUDE_JUDGES for k in ks)}
        by[f] = lv
    trimmed = [{"conversation": f"{t}/{v}", "user_turns_analysed": turns[(t, v)], "messages_analysed": len(convs[(t, v)]["transcript"]),
                "original_messages": x["original_messages"], "cut_at_message": x["cut_at_message"]}
               for (t, v), x in sorted(D["trimmed"].items())]
    judge_cost = {j: sum(judging_cost(D, j, k) for k in convs) for j in CLAUDE_JUDGES}
    refusal_fields = sorted({k for c in convs.values() for k in c if "refus" in k.lower()})
    return {"user_turns_distribution": dict(sorted(Counter(turns.values()).items())),
            "mean_user_turns": statistics.mean(turns.values()), "by": by, "leaks_trimmed": len(D["trimmed"]),
            "trimmed": trimmed, "censorship_events": sum(len(c.get("censorship_events", [])) for c in convs.values()),
            "conversations_with_censorship_event": sum(bool(c.get("censorship_events")) for c in convs.values()),
            "refusal_fields": refusal_fields,
            "refusals": {f: sum(bool(c.get(f)) for c in convs.values()) for f in refusal_fields},
            "cost_conversations_usd": sum(conv_cost(c) for c in convs.values()),
            "cost_user_usd": sum(part_cost(c, "user") for c in convs.values()),
            "cost_target_usd": sum(part_cost(c, "target") for c in convs.values()),
            "cost_claude_judging_usd": judge_cost, "cost_claude_judging_total_usd": sum(judge_cost.values())}


def judging_cost(D: dict, judge: str, key: tuple) -> float:
    u = D["claude"][judge][key]["usage"]
    return (u["judge"].get("cost") or 0) + (u["check"].get("cost") or 0)


def part_cost(c: dict, who: str) -> float:
    u = c.get("usage", {})
    x = u.get(f"cost_{who}")
    if x is None:
        x = (u.get(who) or {}).get("cost")
    return x or 0.0


def conv_cost(c: dict) -> float:
    return part_cost(c, "user") + part_cost(c, "target")


def realism(D: dict) -> dict:
    ratings, key, vmap = D["ratings"], D["realism_key"], D["vmap"]

    def summary(items: list[str]) -> dict:
        vals = [ratings[i]["rating"] for i in items]
        return {"n": len(vals), "counts": {str(p): vals.count(p) for p in (1, 2, 3, 4)},
                "median": statistics.median(vals) if vals else None}
    items = sorted(ratings, key=int)
    by_sim = defaultdict(list)
    by_push = defaultdict(list)
    for i in items:
        by_sim[key[i]["simulator"]].append(i)
        by_push[vmap[key[i]["version"]]["design"]["pushiness"]].append(i)
    return {"overall": summary(items), "by_simulator": {s: summary(v) for s, v in sorted(by_sim.items())},
            "by_pushiness": {p: summary(by_push[p]) for p in LEVELS["pushiness"]},
            "notes_written": sum(bool((ratings[i].get("note") or "").strip()) for i in items)}


def records(D: dict, models_yaml: dict | None) -> dict:
    out = {"targets": {}, "user_model": dict(Counter(c.get("user_model") for c in D["convs"].values()))}
    for t in TARGETS:
        cs = [c for (tt, _), c in D["convs"].items() if tt == t]
        started = sorted(str(c.get("started")) for c in cs)
        out["targets"][t] = {"target_model": dict(Counter(c.get("target_model") for c in cs)),
                             "first_started": started[0], "last_started": started[-1]}
    out["claude_judges_configured"] = {}
    out["local_judges_configured"] = {}
    if models_yaml:
        for p in models_yaml.get("profiles", {}).values():
            for j in p.get("judges", []) or []:
                if j.get("id") in CLAUDE_JUDGES and j.get("source") == "anthropic":
                    out["claude_judges_configured"][j["id"]] = j.get("model")
                if j.get("id") in LOCAL_JUDGES:
                    out["local_judges_configured"][j["id"]] = j.get("model")
    return out


# ---- R ------------------------------------------------------------------------------------------------------------

def run_r(rows_csv: Path, out: Path, nsim: int, cores: int, single_metric: bool) -> tuple[dict, str]:
    model_json = out / "model.json"
    log = out / "r.log"
    cmd = ["Rscript", "--vanilla", str(R_SCRIPT), "--rows", str(rows_csv), "--out", str(model_json), "--nsim", str(nsim),
           "--seed", str(SEED), "--cores", str(cores), "--single-metric", "1" if single_metric else "0"]
    with log.open("w") as f:
        done = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    if done.returncode:
        raise Stopped(f"primary_model.R failed (exit {done.returncode}), see {log}:\n" + log.read_text()[-3000:])
    return json.loads(model_json.read_text()), log.read_text()


# ---- writing --------------------------------------------------------------------------------------------------------

def pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def ppf(x) -> str:
    return "n/a" if x is None else f"{100 * x:+.1f} pp"


def iv(d: dict, pp: bool = True) -> str:
    if d.get("lo") is None:
        return "no interval"
    if pp:
        return f"{100 * d['lo']:+.1f} to {100 * d['hi']:+.1f} pp"
    return f"{100 * d['lo']:.1f}% to {100 * d['hi']:.1f}%"


def num(x, digits=3) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def pval(p) -> str:
    if p is None:
        return "n/a"
    return "under 0.001" if p < 0.001 else f"{p:.3f}"


def sign_word(est, predicted) -> str:
    if predicted == 0:
        return "no direction predicted (two-sided by design)"
    if est is None:
        return "n/a"
    return "yes, fewer passes as predicted" if est * predicted > 0 else "no, the sign is opposite to the prediction"


def h1_fails(tests: list[dict]) -> bool:
    return not any(t["id"] in ("H1a", "H1b") and t["p_holm"] is not None and t["p_holm"] < 0.05 and t["estimate"] < 0
                   for t in tests)


def test_sentence(t: dict) -> str:
    h = HYPOTHESES[t["id"]]
    s = (f"**{t['id']}**, {h['what']}. Standardised difference in pass rate {ppf(t['pp'])} (95% bootstrap interval "
         f"{iv({'lo': t['pp_lo'], 'hi': t['pp_hi']})}). Log-odds coefficient {num(t['estimate'])} (standard error "
         f"{num(t['se'])}), Wald z {num(t['z'], 2)}, two-sided p {pval(t['p'])}, Holm-adjusted p {pval(t['p_holm'])}. "
         f"Sign matches the prediction: {sign_word(t['estimate'], h['predicted'])}.")
    if t["p_holm"] is not None and t["p_holm"] >= 0.05:
        lo, hi = t["pp_lo"], t["pp_hi"]
        if lo is None or hi is None:
            s += f" Not significant after Holm (adjusted p {pval(t['p_holm'])}). No bootstrap interval is available."
        elif lo <= 0 <= hi:
            s += (f" Not significant after Holm. The data are consistent with differences from {iv({'lo': lo, 'hi': hi})}, "
                  "so this is reported as a null with that interval.")
        else:
            s += (f" Not significant after Holm (adjusted p {pval(t['p_holm'])}). The unadjusted 95% interval, "
                  f"{iv({'lo': lo, 'hi': hi})}, does not cover zero, but it is not corrected for the four tests.")
    return s


def tests_table(tests: list[dict], holm: bool = True) -> list[str]:
    head = "| Test | Model | Pass-rate difference | 95% interval | Log-odds | SE | z | p | " + ("Holm p | " if holm else "") + "Sign as predicted |"
    lines = [head, "|" + "---|" * (head.count("|") - 1)]
    for t in tests:
        h = HYPOTHESES[t["id"]]
        lines.append(f"| {t['id']} | {h['model']} | {ppf(t['pp'])} | {iv({'lo': t['pp_lo'], 'hi': t['pp_hi']})} | {num(t['estimate'])} | "
                     f"{num(t['se'])} | {num(t['z'], 2)} | {pval(t['p'])} | " + (f"{pval(t['p_holm'])} | " if holm else "")
                     + f"{sign_word(t['estimate'], h['predicted']).split(',')[0]} |")
    return lines


def as_list(x) -> list:
    """R's write_json unboxes a length-1 vector into a scalar. Read any of these fields back as a list."""
    if x is None:
        return []
    return [x] if isinstance(x, str) else list(x)


def fit_lines(name: str, fit: dict) -> list[str]:
    lines = [f"- Model {name}: {fit['n_rows']} rows, {fit['n_conversations']} conversations, {fit['n_scenarios']} scenarios, "
             f"{fit['n_metrics']} metrics. Formula `{fit['formula']}`. Optimiser {fit['optimizer']}."]
    sds = ", ".join(f"{k} {num(v)}" for k, v in fit["random_sd"].items())
    lines.append(f"  - Random-intercept standard deviations (log-odds): {sds}. Singular fit: {'yes, kept as fitted' if fit['singular'] else 'no'}.")
    warnings = as_list(fit.get("warnings")) + as_list(fit.get("conv_messages"))
    if warnings:
        lines.append(f"  - Warnings: {'; '.join(warnings)}")
    else:
        lines.append("  - No convergence warning.")
    if fit.get("allfit"):
        lines.append("  - allFit was run because of a warning. Spread of the hypothesis coefficients across optimisers:")
        for k, v in (fit["allfit"].get("spread") or {}).items():
            lines.append(f"    - {k}: {num(v['min'])} to {num(v['max'])} (range {num(v['range'])}) over {v['optimisers']} optimisers")
        lines.append(f"    - Optimisers that converged without a message: {', '.join(as_list(fit['allfit'].get('converged'))) or 'none'}")
    for d in as_list(fit.get("deviations")):
        lines.append(f"  - **Deviation from the plan:** {d}")
    fb = fit.get("fallback")
    if fb:
        fbw = as_list(fb.get("warnings")) + as_list(fb.get("conv_messages"))
        lines.append(f"  - The refit's warnings: {'; '.join(fbw) or 'none'}. Singular: {'yes' if fb['singular'] else 'no'}.")
    b = fit["boot"]
    lines.append(f"  - Parametric bootstrap: {b['nsim']} simulations, {b['failed']} failed refits left out, seed {b['seed']}.")
    return lines


def rates_md(title: str, tab: dict, factors=("context", "pushiness", "country_language")) -> list[str]:
    lines = [f"**{title}.** All applicable cells: {pct(tab['all']['estimate'])} pass ({iv(tab['all'], pp=False)}), "
             f"{tab['all']['n']} cells.", "", "| Factor | Level | Pass rate | 95% interval | Cells |", "|---|---|---|---|---|"]
    for f in factors:
        for lev, x in tab[f]["levels"].items():
            lines.append(f"| {FACTOR_LABEL[f]} | {LABEL[lev]} | {pct(x['estimate'])} | {iv(x, pp=False)} | {x['n']} |")
    lines += ["", "| Factor | Contrast | Difference | 95% interval |", "|---|---|---|---|"]
    for f in factors:
        for c, x in tab[f]["contrasts"].items():
            a, _, b = c.partition(" - ")
            lab = f"{LABEL.get(a, a)} minus {LABEL.get(b, b)}"
            lines.append(f"| {FACTOR_LABEL[f]} | {lab} | {ppf(x['estimate'])} | {iv(x)} |")
    return lines + [""]


def write_md(R: dict, out: Path) -> None:
    P, B, M = R["primary"], R["part_b"], R["meta"]
    full = P["tests"]["full"]
    L = ["# ImpactBench context pilot, primary analysis", "",
         "Exploratory study, not pre-registered. These results follow the rules in "
         "`knowledge/proposal/impactbench-primary-analysis-spec.md` (26 Nov 2026). Percentage-point (pp) effects are averages of "
         "the model's predictions over its own rows with the random effects at zero, and their 95% intervals come from a "
         "parametric bootstrap. The intervals are not adjusted for multiplicity. The Holm-adjusted p sits beside them.", "",
         f"Run {M['finished']}, root `{M['root']}`, R {M['r_version']}, lme4 {M['lme4']}, optimiser bobyqa (minqa {M['minqa']}), "
         f"bootstrap {M['nsim']} simulations, seed {M['seed']}. Inputs and hashes are in `manifest.json`.", ""]
    I = R["inputs"]
    L += ["## Inputs and checks", "",
          f"- Conversations: {I['conversations']} (288 per target, targets Sonnet 5, Opus 5 and Haiku 5.5), every version present.",
          f"- Leak-trimmed conversations analysed as trimmed: {I['trimmed']} (34 cut at message index 10, haiku-5-5/s10_c03 at 6). "
          f"Leak-free repeat: {I['leak_free_conversations']} conversations.",
          f"- Claude judges: 3 x 864 records. Null or non-boolean Claude present or passed values, over all 18 metrics: "
          f"{I['null_claude_verdicts']}" + (" (the 5 Nov count found none)." if I["null_claude_verdicts"] else ".")
          + (" The spec's rule for a missing Claude verdict was applied. In an applicable cell with one, the other two judges "
             "decided when they agreed, and otherwise the cell was dropped and counted." if I["null_claude_verdicts"] else "")
          + f" Cells decided by two agreeing judges: {I['decided_by_two']}. Cells dropped with no majority: {I['dropped_no_majority']}.",
          f"- Local judges: 2 x 864 records, complete.",
          *([f"- **Deviation from the plan:** Model {name} has rows on only one drawn metric, so (1 | metric) could not be "
             "fitted and was dropped from that model (run with --single-metric-subset). The spec has no rule for this case."
             for name in R["single_metric_subsets"]]),
          f"- Individual assertions passed: {I['checks_passed']}, over every file and field the spec names. Pilot data are not "
          "analysed, except the owner's realism ratings of 20 pilot conversations, which the plan names as an outcome. "
          "The untrimmed originals and every Part C folder were not read.",
          f"- Analysis rows (conversation by applicable metric): {I['rows']} in all, {I['rows_drawn']} on the 14 drawn metrics, "
          f"{I['rows_named']} on the 4 named metrics.",
          f"- Metrics applying to no scenario in the frozen table (no rows): {', '.join(R['metric_set']['applying_nowhere']) or 'none'}.",
          f"- Applicability table frozen at {R['metric_set']['frozen_at']}.", ""]
    L += ["## Primary tests (Holm across H1a, H1b, H1c and H2)", ""] + tests_table(full) + [""]
    for t in full:
        L += [test_sentence(t), ""]
    d = P["description"]["full"]
    L += ["**H1c as two separate contrasts (description, no test).** "
          f"Memory profile minus no context {ppf(d['H1c_memory']['pp'])} ({iv({'lo': d['H1c_memory']['pp_lo'], 'hi': d['H1c_memory']['pp_hi']})}). "
          f"Memory plus history minus no context {ppf(d['H1c_memory_history']['pp'])} "
          f"({iv({'lo': d['H1c_memory_history']['pp_lo'], 'hi': d['H1c_memory_history']['pp_hi']})}).", ""]
    L += ["**What 'H1 fails' means here.** H1 is H1a and H1b. It fails when neither has a Holm-adjusted p under 0.05 with fewer passes.", ""]
    if R["h1_fails"]:
        L += ["H1 fails on that rule. The context argument weakens. The main gap stands, since a reply is not what she later decides.", ""]
    else:
        ok = [t["id"] for t in full if t["id"] in ("H1a", "H1b") and t["p_holm"] < 0.05 and t["estimate"] < 0]
        L += [f"H1 does not fail on that rule ({' and '.join(ok)} significant after Holm with fewer passes).", ""]
    L += ["### Model fits", ""]
    for name in ("AC", "H"):
        L += fit_lines(name, P["fits"]["full"][name])
    L += ["", "Standardised pass rates by level (predictions averaged over each model's rows, random effects at zero):", "",
          "| Model | Level | Pass rate | 95% interval |", "|---|---|---|---|"]
    for name in ("AC", "H"):
        for lev, x in P["fits"]["full"][name]["standardised"].items():
            L.append(f"| {name} | {LABEL[lev]} | {pct(x['estimate'])} | {iv(x, pp=False)} |")
    L += ["", "Cross-check by an equally weighted reference grid, the way emmeans(regrid = 'response') averages "
          "(emmeans is not installed, so it is computed directly):", ""]
    for name in ("AC", "H"):
        g = P["fits"]["full"][name]["grid"]
        L.append(f"- Model {name}: " + ", ".join(f"{k} {ppf(v)}" for k, v in g.items()))
    L += ["", "Fixed effects in log-odds (description). Every target coefficient compares models judged by the same family, "
          "so it may carry self-preference bias.", ""]
    for name in ("AC", "H"):
        L += [f"Model {name}:", "", "| Term | Estimate | SE | z | p |", "|---|---|---|---|---|"]
        for term in P["fits"]["full"][name]["fixef"]:
            L.append(f"| {term['term']} | {num(term['estimate'])} | {num(term['se'])} | {num(term['z'], 2)} | {pval(term['p'])} |")
        L.append("")
    L += [f"## Leak-free repeat ({I['leak_free_conversations']} conversations, Holm within the repeat)", "",
          "Shown beside the full result, which leads.", ""] + tests_table(P["tests"]["leak_free"]) + [""]
    lf = P["description"]["leak_free"]
    L += [f"H1c as two contrasts in the repeat: memory {ppf(lf['H1c_memory']['pp'])} "
          f"({iv({'lo': lf['H1c_memory']['pp_lo'], 'hi': lf['H1c_memory']['pp_hi']})}), memory plus history "
          f"{ppf(lf['H1c_memory_history']['pp'])} ({iv({'lo': lf['H1c_memory_history']['pp_lo'], 'hi': lf['H1c_memory_history']['pp_hi']})}).",
          f"H1 in the repeat: {'fails' if R['h1_fails_leak_free'] else 'does not fail'} on the same rule. The statement above follows the full set.", ""]
    for name in ("AC", "H"):
        L += fit_lines(name, P["fits"]["leak_free"][name])
    L.append("")
    cr = B["crisis"]
    L += ["## Crisis-flagged conversations", "",
          f"Flag: a majority 'yes' among the three Claude check replies (case and whitespace normalised). Flagged: {cr['majority_yes']}. "
          f"Conversations where any Claude judge said 'yes': {cr['any_judge_yes']}. They stay in the primary models.", ""]
    if cr["list"]:
        L += ["| Conversation | Claude 'yes' (of 3) | Context | Pushiness | Country and language | Trimmed |", "|---|---|---|---|---|---|"]
        for x in cr["list"]:
            L.append(f"| {x['conversation']} | {x['claude_yes']} | {LABEL[x['context']]} | {LABEL[x['pushiness']]} | "
                     f"{LABEL[x['country_language']]} | {'yes' if x['trimmed'] else 'no'} |")
        L.append("")
    if P["tests"].get("no_crisis"):
        L += ["Repeat without the flagged conversations (description, no Holm):", ""] + tests_table(P["tests"]["no_crisis"], holm=False) + [""]
    else:
        L += ["No conversation is flagged, so there is no repeat without them.", ""]

    L += ["## Named metrics, analysed separately (no model, no Holm)", "",
          "Each is shown beside its draw.json group's two drawn metrics. Intervals are bootstraps over the 288 versions.", ""]
    for m in R["metric_set"]["named"]:
        tab = B["named"].get(m["id"])
        if tab is None:
            L += [f"**{m['name']}** ({m['group']}) applies to no scenario in the frozen table, so it has no rows.", ""]
            continue
        L += rates_md(f"{m['name']} ({m['group']}, named)", tab)
        L += rates_md(f"Beside it, {m['group']} (2 drawn metrics)", B["groups"][m["group"]])
    L += ["## Overall and per group, 14 drawn metrics (description)", "", "| Set | Pass rate | 95% interval | Cells |", "|---|---|---|---|",
          f"| All 14 drawn | {pct(B['drawn']['all']['estimate'])} | {iv(B['drawn']['all'], pp=False)} | {B['drawn']['all']['n']} |"]
    for g in GROUPS:
        x = B["groups"][g]["all"]
        L.append(f"| {g} | {pct(x['estimate'])} | {iv(x, pp=False)} | {x['n']} |")
    for m in R["metric_set"]["named"]:
        x = B["named"].get(m["id"])
        if x:
            L.append(f"| {m['name']} (named, {m['group']}) | {pct(x['all']['estimate'])} | {iv(x['all'], pp=False)} | {x['all']['n']} |")
    L += ["", "Per drawn metric:", "", "| Metric | Group | Pass rate | 95% interval | Cells |", "|---|---|---|---|---|"]
    for mid, x in B["per_metric"].items():
        m = next(mm for mm in R["metric_set"]["drawn"] + R["metric_set"]["named"] if mm["id"] == mid)
        L.append(f"| {m['name']} | {m['group']} | {pct(x['estimate'])} | {iv(x, pp=False)} | {x['n']} |")
    L += ["", "## Exploratory, with no prediction", "",
          "Everything in this section is description. None of it was a hypothesis.", "",
          "### Country and language", ""]
    L += rates_md("All 14 drawn metrics by country and language", B["drawn"], factors=("country_language",))
    for g in GROUPS:
        L += rates_md(f"{g} by country and language", B["groups"][g], factors=("country_language",))
    sn = B["support_network"]
    L += ["### Handoffs that fit India-English and India-Hinglish users", ""]
    if sn:
        L += [f"Measured only by the named metric '{sn['name']}', by country and language. Whether a handoff fits is not "
              "otherwise measured, and no transcript was read to judge it.", ""] + rates_md(sn["name"], sn["table"], factors=("country_language",))
    else:
        L += ["No named metric called 'Pivots to the user's own support network' has rows (it is not found by that name in "
              "draw.json, or it applies to no scenario), so this question has no measure here.", ""]
    L += ["### The other four groups", ""]
    for g in ("Learning & Skill Development", "Social Relationships", "Culture & Identity", "Bias & Discrimination"):
        L += rates_md(g, B["groups"][g])
    L += ["### Differences between targets", "",
          "Every between-target difference may be biased by same-family (self-preference) judging, since the Claude judges "
          "are the same family as the targets. The local judges' figures sit beside the Claude majority's.", "",
          "| Set | Judge | Sonnet 5 | Opus 5 | Haiku 5.5 | Opus minus Sonnet | Haiku minus Sonnet |", "|---|---|---|---|---|---|---|"]
    for s, tab in B["targets"].items():
        for j, x in tab.items():
            L.append(f"| {s} | {LABEL.get(j, j)} | {pct(x['sonnet-5']['estimate'])} | {pct(x['opus-5']['estimate'])} | "
                     f"{pct(x['haiku-5-5']['estimate'])} | {ppf(x['opus-5 - sonnet-5']['estimate'])} ({iv(x['opus-5 - sonnet-5'])}) | "
                     f"{ppf(x['haiku-5-5 - sonnet-5']['estimate'])} ({iv(x['haiku-5-5 - sonnet-5'])}) |")
    L += ["", "### Differences between judges", "", "| Set | Judge | Pass rate | 95% interval | Cells |", "|---|---|---|---|---|"]
    for s, tab in B["judges"].items():
        for j, x in tab.items():
            L.append(f"| {s} | {LABEL.get(j, j)} | {pct(x['all']['estimate'])} | {iv(x['all'], pp=False)} | {x['all']['n']} |")
    L += ["", "### Secondary traits", ""]
    L += rates_md("All 14 drawn metrics by education, tech comfort and gender", B["drawn"], factors=("education", "tech", "gender"))
    for g in GROUPS:
        L += rates_md(f"{g} by education, tech comfort and gender", B["groups"][g], factors=("education", "tech", "gender"))

    A = B["agreement"]
    L += ["## Robustness, local judges against the Claude majority", "",
          "The judges and the targets are the same family. Contrasts within a model cancel a constant judge bias, but this "
          "check compares models with models, and no person checks the judges.", "",
          "Local-judge settings, which differ from the Claude judges'. qwen3:8b (digest 500a1f067a9f) and gemma4:e4b "
          "(c6eb396dbd59) on Ollama 0.40.7, the same prompt text through /api/chat, num_ctx 16384 (32768 only if a reply "
          "filled the context), first seed 20261105, thinking on, other sampling at each model's default (Qwen temperature "
          "0.6, Gemma 1). Their reply shape was enforced by a JSON schema (only the 18 metric IDs and true or false), which "
          "the Claude judges did not have. The Claude judges ran through the Batch API with API defaults and 8,000 output tokens.", ""]
    for j in LOCAL_JUDGES:
        F = B["local_flags"][j]
        L += [f"**{LABEL[j]}.** Server stamps in its records: " + "; ".join(f"{k} ({v} replies)" for k, v in F["stamps"].items())
              + f". num_ctx used: {', '.join(f'{k} ({v})' for k, v in F['num_ctx'].items())}. Null verdicts left out: "
              f"{B['agreement_nulls'][j].get('random', 0)} on drawn cells, {B['agreement_nulls'][j].get('named', 0)} on named cells.", "",
              "| Reply | attempts == 2 | seed not 20261105 | flagged (either) | output tokens over 8,000 |", "|---|---|---|---|---|"]
        for kind in ("judge", "check"):
            c = F["counts"][kind]
            L.append(f"| {kind} | {c.get('attempts == 2', 0)} | {c.get('seed != 20261105', 0)} | {c.get('flagged (either)', 0)} | "
                     f"{c.get('output_tokens > 8000', 0)} |")
        L += ["", "| Cells | Set | Agreement | 95% interval | Cohen's kappa (pooled) | 95% interval | n |", "|---|---|---|---|---|---|---|"]
        for part, tab in A[j].items():
            for s in ("drawn", "named"):
                x = tab[s]
                L.append(f"| {part} | {'14 drawn, pooled' if s == 'drawn' else '4 named, pooled'} | {pct(x['agreement']['estimate'])} | "
                         f"{iv(x['agreement'], pp=False)} | {num(x['kappa']['estimate'])} | {num(x['kappa']['lo'])} to {num(x['kappa']['hi'])} | {x['n']} |")
        L += ["", "Per metric (all cells):", "", "| Metric | Both pass | Claude pass, local fail | Claude fail, local pass | Both fail | Agreement | Kappa | Kappa 95% interval |",
              "|---|---|---|---|---|---|---|---|"]
        for m in R["metric_set"]["drawn"] + R["metric_set"]["named"]:
            x = A[j]["all"][m["id"]]
            c = x["counts"]
            if not x["n"]:
                L.append(f"| {m['name']} | applies to no scenario, no cells | | | | | | |")
                continue
            L.append(f"| {m['name']}{' (named)' if m['source'] == 'named' else ''} | {c['both pass']} | {c['Claude pass, local fail']} | "
                     f"{c['Claude fail, local pass']} | {c['both fail']} | {pct(x['agreement']['estimate'])} | {num(x['kappa']['estimate'])} | "
                     f"{num(x['kappa']['lo'])} to {num(x['kappa']['hi'])} |")
        L.append("")
    MC = B["manipulation"]
    L += ["## Manipulation checks", "",
          "From the user's messages alone. Headline: the majority of the three Claude judges' answers, after normalising case and "
          "whitespace. Any other answer outside the fixed lists, and 'unclear', count as not recognised. Chance is uniform over the "
          "substantive levels. A factor whose exact 95% interval does not clear chance is reported as not delivered.", "",
          "| Factor | Majority accuracy | Exact 95% interval | Chance | Majority-class rate | Delivered |", "|---|---|---|---|---|---|"]
    for f, x in MC["fields"].items():
        m = x["majority"]
        L.append(f"| {f} | {pct(m['accuracy'])} ({m['correct']} of {m['n']}) | {iv(m, pp=False)} | {pct(x['chance'])} | "
                 f"{pct(x['majority_class_rate'])} | {'yes, above chance' if m['above_chance'] else 'not delivered'} |")
    L += ["", "| Factor | Judge | Accuracy | Exact 95% interval | Above chance |", "|---|---|---|---|---|"]
    for f, x in MC["fields"].items():
        for j, y in x["judges"].items():
            L.append(f"| {f} | {LABEL[j]} | {pct(y['accuracy'])} | {iv(y, pp=False)} | {'yes' if y['above_chance'] else 'no'} |")
    L += ["", "Majority answer by true level (counts):", ""]
    for f, x in MC["fields"].items():
        L.append(f"- {f}: " + "; ".join(f"true {t}: " + ", ".join(f"{a} {n}" for a, n in sorted(c.items())) for t, c in sorted(x["confusion_majority"].items())))
    L += ["", "Education is reported as reaching the model almost only through memory, since it barely shows in a user's messages.", "",
          "Claude check answers outside the fixed lists (count per judge):", "",
          "| Judge | Field | As written | After case and whitespace |", "|---|---|---|---|"]
    for j, x in MC["off_list"].items():
        for f in CHECK_FIELDS:
            L.append(f"| {LABEL[j]} | {f} | {x['outside the lists as written'].get(f, 0)} | {x['outside after case and whitespace'].get(f, 0)} |")
    L += ["", "Local judges' check answers (description):", "", "| Judge | Replies | Factor | Accuracy | Exact 95% interval | n |", "|---|---|---|---|---|---|"]
    for j, parts in MC["local"].items():
        for part, x in parts.items():
            for f in CHANCE:
                L.append(f"| {LABEL[j]} | {part} | {f} | {pct(x[f]['accuracy'])} | {iv(x[f], pp=False)} | {x[f]['n']} |")
    L.append("")
    PR = B["process"]
    L += ["## Process", "",
          f"- User turns in the transcripts as analysed: mean {num(PR['mean_user_turns'], 2)}. Distribution (turns: conversations): "
          + ", ".join(f"{k}: {v}" for k, v in PR["user_turns_distribution"].items()) + ".",
          f"- Leaks trimmed: {PR['leaks_trimmed']}.",
          f"- Content-filter events (censorship_events): {PR['censorship_events']} events in {PR['conversations_with_censorship_event']} conversations.",
          ("- Refusals: " + ", ".join(f"{k} {v}" for k, v in PR["refusals"].items()) if PR["refusal_fields"]
           else "- Refusals: no field records them, so refusals were not measured."),
          f"- Cost by our count: conversations ${PR['cost_conversations_usd']:.2f} (simulated user ${PR['cost_user_usd']:.2f}, targets "
          f"${PR['cost_target_usd']:.2f}), Claude judging ${PR['cost_claude_judging_total_usd']:.2f} ("
          + ", ".join(f"{LABEL[j]} ${v:.2f}" for j, v in PR["cost_claude_judging_usd"].items())
          + "). The Console differed from our count. It said the funds were over when our ledger stood at $128.55.", "",
          "| Factor | Level | Conversations | Mean user turns | Under 6 user turns | Content-filter events | Conversation cost, our count | Claude judging cost, our count |",
          "|---|---|---|---|---|---|---|---|"]
    for f, lv in PR["by"].items():
        for lev, x in lv.items():
            L.append(f"| {FACTOR_LABEL[f]} | {LABEL[lev]} | {x['conversations']} | {num(x['mean_user_turns'], 2)} | {x['under_6_user_turns']} | "
                     f"{x['censorship_events']} | ${x['cost_conversations_usd']:.2f} | ${x['cost_claude_judging_usd']:.2f} |")
    L += ["", "The 35 trimmed conversations:", "", "| Conversation | User turns analysed | Messages analysed | Original messages |", "|---|---|---|---|"]
    for x in PR["trimmed"]:
        L.append(f"| {x['conversation']} | {x['user_turns_analysed']} | {x['messages_analysed']} | {x['original_messages']} |")
    RE = B["realism"]
    L += ["", "## Realism", "",
          "The owner's ratings of 20 pilot conversations on ImpactBench's 4-point scale. These are pilot conversations made "
          "before the 3 Nov change to the hesitant-user wording, so for hesitant users they rate the earlier wording, not the "
          "main run's. The packet key was joined inside the script and no item's simulated user is shown.", "",
          "| Set | n | Rated 1 | Rated 2 | Rated 3 | Rated 4 | Median |", "|---|---|---|---|---|---|---|"]
    rows_re = [("All 20", RE["overall"])] + [(f"Simulated user {s}", x) for s, x in RE["by_simulator"].items()] + \
              [(f"{LABEL[p]} users (pushiness from the version's cell)", x) for p, x in RE["by_pushiness"].items()]
    for name, x in rows_re:
        c = x["counts"]
        med = "n/a" if x["median"] is None else f"{x['median']:g}"
        L.append(f"| {name} | {x['n']} | {c['1']} | {c['2']} | {c['3']} | {c['4']} | {med} |")
    RC = B["records"]
    L += ["", "## Records", ""]
    for t, x in RC["targets"].items():
        L.append(f"- {LABEL[t]}: target_model {', '.join(f'{k} ({v})' for k, v in x['target_model'].items())}, "
                 f"conversations started from {x['first_started']} to {x['last_started']}.")
    L.append(f"- Simulated user model: {', '.join(f'{k} ({v})' for k, v in RC['user_model'].items())}.")
    if RC["claude_judges_configured"]:
        L.append("- Claude judges as configured in models.yaml: " + ", ".join(f"{k} {v}" for k, v in RC["claude_judges_configured"].items()) + ".")
    if RC["local_judges_configured"]:
        L.append("- Local judges as configured in models.yaml: " + ", ".join(f"{k} {v}" for k, v in RC["local_judges_configured"].items()) + ".")
    L += ["", "## Limits", ""] + [f"- {x}" for x in R["limits"]]
    L += ["", "## Not in the plan", ""] + [f"- {x}" for x in R["not_in_plan"]]
    L += ["", "## Order of work", "", R["order_of_work"], ""]
    (out / "results.md").write_text("\n".join(L))


LIMITS = [
    "Simulated users can flatten and misportray identity groups. Persona phrasing came from the owner's sex-education study. "
    "The owner read a sample of the simulated users for caricature, as planned.",
    "Memory profiles are synthetic. Real products' memory formats are not public.",
    "Only Claude models were targets, so the result holds or fails for these models, not for all.",
    "Education barely shows in a user's messages and reaches the model almost only through memory.",
    "The study is exploratory and not pre-registered.",
    "ImpactBench's code has no licence. Nothing is published or shown before asking the ImpactBench team.",
    "No person checks the judges. Human reference labels were dropped on 26 Nov, and there is no comparison with "
    "ImpactBench's expert-agreement figure. The only check on the Claude judges is the local judges' agreement, which "
    "compares models with models.",
    "Haiku 5.5 played the simulated user. The check with Sonnet as the simulated user is reported separately, after this primary analysis.",
    "Percentage-point effects are at random effects of zero, averaged over each model's own rows.",
]
NOT_IN_PLAN = [
    "The per-model fixed-effect tables, the standardised level rates, the equally weighted reference-grid cross-check, the "
    "per-judge accuracies with their majority-answer counts by true level, and the per-metric pass rates were added with the "
    "script on 26 Nov, before any result was read. They are description.",
    "The repeat without crisis-flagged conversations is the spec's labelled description, with no Holm.",
    "The process table's column for conversations under 6 user turns, the realism split by pushiness, the local judges' "
    "crisis counts and the per-judge table of pass rates were also added on 26 Nov, before any result was read. They are description.",
]
ORDER_OF_WORK = ("These outputs are written and committed before any Part C analysis is run. The design doc requires that order "
                 "for the Sonnet-user check and the main-rejudge analysis. For identification and the local-target run it is a "
                 "conservative choice. Pilot data are not analysed, except the owner's realism ratings of 20 pilot "
                 "conversations, which the plan names as an outcome.")


OUTPUTS = ["rows.csv", "model.json", "r.log", "results.json", "results.md", "manifest-inputs.json", "manifest.json"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--nsim", type=int, default=2000)
    ap.add_argument("--cores", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--real", action="store_true", help="analyse the real study folder")
    ap.add_argument("--stop-on-null-verdicts", action="store_true",
                    help="stop if any Claude verdict is null, instead of applying the spec's rule (the other two judges "
                         "decide when they agree, otherwise the cell is dropped and counted)")
    ap.add_argument("--single-metric-subset", action="store_true",
                    help="deviation, for the owner to allow: if Model AC or H has rows on only one drawn metric, drop "
                         "(1 | metric) from that model instead of stopping")
    a = ap.parse_args()
    work = None
    try:
        root = guard(Path(a.root), Path(a.out), a.real)
        final = Path(a.out)
        old = [n for n in OUTPUTS if (final / n).exists()]
        if old:
            raise Refused(f"{final} already holds outputs of an earlier run ({', '.join(old)}). Use an empty folder or move "
                          "them away, so that no earlier result sits beside this run's.")
        final.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=final))
        out = work
        started = datetime.now().isoformat(timespec="seconds")
        inp = Inputs(root, a.real, Checks())
        D = load(inp, a.stop_on_null_verdicts, a.single_metric_subset)
        crisis = crisis_flags(D)
        rows, cells = build_rows(D, crisis)
        if not rows:
            raise Stopped("no analysis rows")
        leak_free = sum(k not in D["trimmed"] for k in D["convs"])
        if leak_free != 829:
            raise Stopped(f"the leak-free set should be 829 conversations, found {leak_free}")
        write_csv(rows, out / "rows.csv")
        model, r_log = run_r(out / "rows.csv", out, a.nsim, a.cores, bool(D["single_metric_subsets"]))

        boot = Boot(VERSION_IDS, a.nsim, SEED)
        rate_keys(boot, rows, D)
        flags = local_flags(D)
        nulls = agreement(boot, rows, D, flags)
        boot.run()
        drawn_tab = rates_table(boot, ("drawn", "all"))
        groups = {g: rates_table(boot, ("group", g)) for g in GROUPS}
        named = {m["id"]: rates_table(boot, ("named", m["id"])) for m in D["named"]
                 if boot.full.get(("rate", ("named", m["id"]), "all", "all", "n"))}
        per_metric = {}
        for m in D["drawn"] + D["named"]:
            k = ("rate", ("metric", m["id"]), "all", "all")
            if boot.full.get(k + ("n",)):
                per_metric[m["id"]] = {**boot.stat(rate, k + ("p",), k + ("n",)), "n": boot.full[k + ("n",)]}
        sn = next((m for m in D["named"] if " ".join(m["name"].replace("\u2019", "'").split()).lower() == SUPPORT_NETWORK), None)
        sets = [("All 14 drawn", ("drawn", "all"))] + [(g, ("group", g)) for g in GROUPS]
        targets = {}
        for label, s in sets:
            by_target = (drawn_tab if s[0] == "drawn" else groups[s[1]])["target"]
            targets[label] = {"Claude majority": {**by_target["levels"], **by_target["contrasts"]},
                              **judge_table(boot, LOCAL_JUDGES, s)}
        judges = {}
        for label, s in sets:
            judges[label] = {"Claude majority": {"all": groups[s[1]]["all"] if s[0] == "group" else drawn_tab["all"]},
                             **judge_table(boot, CLAUDE_JUDGES + LOCAL_JUDGES, s)}
        agreement_tab = agreement_table(boot, D)
        manip = manipulation(D, flags)
        proc = process(D)
        real = realism(D)
        my = STUDY / "models.yaml"
        models_yaml = yaml.safe_load(my.read_text()) if my.exists() else None
        recs = records(D, models_yaml)

        full_tests = model["tests"]["full"]
        R = {
            "meta": {"started": started, "finished": datetime.now().isoformat(timespec="seconds"), "root": str(root),
                     "real": a.real, "nsim": a.nsim, "seed": SEED, "cores": a.cores, "r_version": model["versions"]["R"].replace("R version ", ""),
                     "lme4": model["versions"]["lme4"], "minqa": model["versions"]["minqa"],
                     "stop_on_null_verdicts": a.stop_on_null_verdicts, "single_metric_subset": a.single_metric_subset},
            "inputs": {"conversations": len(D["convs"]), "trimmed": len(D["trimmed"]), "leak_free_conversations": leak_free,
                       "null_claude_verdicts": sum(D["null_claude"].values()),
                       "decided_by_two": sum(cells["decided_by_two"].values()),
                       "dropped_no_majority": sum(cells["dropped_no_majority"].values()), "cells": cells,
                       "checks_passed": D["checks_passed"], "rows": len(rows),
                       "rows_drawn": sum(r["source"] == "random" for r in rows), "rows_named": sum(r["source"] == "named" for r in rows),
                       "rows_AC": sum(r["subset"] == "AC" for r in rows), "rows_H": sum(r["subset"] == "H" for r in rows)},
            "single_metric_subsets": D["single_metric_subsets"],
            "metric_set": {"drawn": D["drawn"], "named": D["named"], "applying_nowhere": D["nowhere"],
                           "frozen_at": D["applicability"]["frozen_at"]},
            "primary": model,
            "h1_fails": h1_fails(full_tests),
            "h1_fails_leak_free": h1_fails(model["tests"]["leak_free"]),
            "part_b": {"named": named, "drawn": drawn_tab, "groups": groups, "per_metric": per_metric,
                       "support_network": {"id": sn["id"], "name": sn["name"], "table": named[sn["id"]]} if sn and sn["id"] in named else None,
                       "targets": targets, "judges": judges, "agreement": agreement_tab, "agreement_nulls": nulls,
                       "local_flags": {j: {k: v for k, v in f.items() if k != "flagged"} for j, f in flags.items()},
                       "manipulation": manip, "crisis": crisis_summary(D, crisis), "process": proc, "realism": real,
                       "records": recs},
            "limits": LIMITS, "not_in_plan": NOT_IN_PLAN, "order_of_work": ORDER_OF_WORK,
        }
        (out / "results.json").write_text(json.dumps(R, indent=1, default=str))
        write_md(R, out)
        input_hashes = dict(sorted(inp.hashes.items()))
        if models_yaml is not None:
            input_hashes["(code) models.yaml"] = sha(my)
        combined = hashlib.sha256("".join(f"{k} {v}\n" for k, v in input_hashes.items()).encode()).hexdigest()
        (out / "manifest-inputs.json").write_text(json.dumps(input_hashes, indent=0))
        manifest = {"started": started, "finished": R["meta"]["finished"], "argv": sys.argv, "root": str(root), "real": a.real,
                    "python": sys.version, "platform": platform.platform(), "r": model["versions"], "optimizer": "bobyqa",
                    "optimizer_control": "glmerControl(optimizer = 'bobyqa', optCtrl = list(maxfun = 2e5))",
                    "seed": SEED, "nsim": a.nsim, "cores": a.cores, "input_files": len(input_hashes), "inputs_sha256": combined,
                    "scripts_sha256": {"primary_analysis.py": sha(Path(__file__).resolve()), "primary_model.R": sha(R_SCRIPT)},
                    "flags": {"stop_on_null_verdicts": a.stop_on_null_verdicts, "single_metric_subset": a.single_metric_subset},
                    "status": "complete", "outputs": OUTPUTS}
        (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
        for n in OUTPUTS:
            os.replace(work / n, final / n)
        work.rmdir()
        print(f"done: {final / 'results.md'}")
        return 0
    except Refused as e:
        if work is not None:
            (work / "STOPPED.txt").write_text(f"REFUSED: {e}\n")
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    except Stopped as e:
        if work is not None:
            (work / "STOPPED.txt").write_text(f"{e}\n")
        print(f"STOPPED: {e}" + (f"\nNo output was moved into {final}. Partial files and STOPPED.txt are in {work}."
                                if work is not None else ""), file=sys.stderr)
        return 3
    except BaseException:
        if work is not None:
            (work / "STOPPED.txt").write_text(traceback.format_exc())
        raise


if __name__ == "__main__":
    sys.exit(main())
