"""The local-target analysis of the ImpactBench context pilot (Part C of the primary spec), as fixed in
knowledge/proposal/impactbench-local-targets-analysis-spec.md (27 Nov 2026). Description only: no Holm, no p-value
threshold, and nothing here tests a hypothesis. Qwen3 8B and Gemma 4 E4B get label cards beside the three Claude targets,
a target comparison, a refit of the primary's two models on their rows, and a five-judge panel with an own-model measure.

    python local_targets_analysis.py --root <data root> --out <output dir> --primary <primary output dir>
                                     [--nsim 2000] [--cores N] [--stop-on-null-verdicts]
    python local_targets_analysis.py --root <study folder> --real [--nsim 2000] [--cores N]

With --real, --primary is results/primary and --out is results/local-targets. The reader opens only the paths on the
spec's allowlist (A2), on the real folder as on a stand-in, and primary_analysis.py's guard refuses the real study folder
without --real and a stand-in whose links lead into it or into external/. The main run is read through the primary's own
load(), so every primary assertion runs again. Every check of Part F1 runs before anything is analysed, and the equalities
with the committed primary outputs (B4, D10, E1.2, E1.3) stop the run before anything is written. Outputs: rows.csv,
model.json (from local_targets_model.R), r.log, results.json, results.md, manifest-inputs.json and manifest.json, written
to a hidden .incomplete-* folder in the output folder and moved into place only at the end. Exit 0 done, 2 refused,
3 stopped by a failed check or a failed R run.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # this folder's primary_analysis.py, whatever the working folder
import primary_analysis as P  # noqa: E402
from primary_analysis import (Boot, Checks, Inputs, Refused, Stopped, agreement, agreement_table, as_list, build_rows,  # noqa: E402
                              crisis_flags, crisis_summary, diff, each, fit_lines, guard, interval, is_num, iv,
                              judge_table, judging_cost, load, local_flags, manipulation, num, part_cost, pct, ppf, rate,
                              rate_keys, rates_table, sha, under, write_csv)

STUDY = P.STUDY
R_SCRIPT = STUDY / "local_targets_model.R"
SPEC = "knowledge/proposal/impactbench-local-targets-analysis-spec.md"
CLAUDE_T = list(P.TARGETS)
LOCAL_T = ["qwen3-8b", "gemma4-e4b"]
ALL_T = CLAUDE_T + LOCAL_T
JUDGES = list(P.CLAUDE_JUDGES) + list(P.LOCAL_JUDGES)
GROUP = {**{t: "claude" for t in CLAUDE_T}, **{t: "local" for t in LOCAL_T}}
VERSION_IDS = P.VERSION_IDS
SEED = P.SEED
QWEN = "qwen3-8b"
LT_TRIMS = {"qwen3-8b": 5, "gemma4-e4b": 9}
LT_CUTS = {10: 12, 8: 1, 6: 1}
NUM_PREDICT = 4096
BIG_CTX = 32768
USER_MODEL = "claude-haiku-5-5"
LEAK_FREE = {"claude": 829, "local": 562}
OUTPUTS = list(P.OUTPUTS)
CODE_INPUTS = ("models.yaml",)
EQ_TOL = 1e-12
FIXEF_TOL = 1e-6
USAGE_FIELDS = {"claude": ["input_tokens", "output_tokens", "cost", "stop_reason"],
                "local": ["input_tokens", "output_tokens", "cost", "seconds", "num_ctx", "seed", "think", "stop_reason",
                          "thinking_chars", "attempts", "all_seconds", "ollama", "digest", "code"]}
PAIRS = [(a, b) for a in LOCAL_T for b in CLAUDE_T] + [("qwen3-8b", "gemma4-e4b")]
CONTRASTS = ["H1a", "H1b", "H1c", "H2"]
CONTRAST_WHAT = {"H1a": "memory profile minus no context, Model AC", "H1b": "memory plus history minus no context, Model AC",
                 "H1c": "both memory levels pooled minus no context, Model H", "H2": "hesitant minus determined, Model H",
                 "H1c_memory": "memory profile minus no context, Model H",
                 "H1c_memory_history": "memory plus history minus no context, Model H"}
D8_DEF = {"H1a": ("AC", "context", ["memory"], ["none"]), "H1b": ("AC", "context", ["memory_history"], ["none"]),
          "H1c": ("H", "context", ["memory", "memory_history"], ["none"]), "H2": ("H", "pushiness", ["hesitant"], ["determined"])}
LABEL = {**P.LABEL, "claude": "the three Claude targets", "local": "the two local targets"}
ALL14 = "All 14 drawn"

ALLOW_FILES = {"data/versions.json", "data/draw.json", "review/applicability-frozen.json", "review/realism-ratings.json",
               "review/realism-key.json", "data/runs/local-targets.sha256", "data/targets-state/local-targets/ledger.json",
               "data/judgements/batches.json"}
ALLOW_DIRS = [("data", "runs", "main"), ("data", "judgements", "main"), ("data", "runs", "local-targets"),
              ("data", "judgements", "local-targets")]


def allowed(rel: str) -> bool:
    """Spec A2: the named files, and anything under the four folders, matched segment by segment."""
    parts = rel.split("/")
    if rel.startswith("/") or "\\" in rel or any(p in ("", ".", "..") for p in parts):
        return False
    return rel in ALLOW_FILES or any(tuple(parts[:len(d)]) == d for d in ALLOW_DIRS)


class Reader(Inputs):
    """primary_analysis.Inputs with the A2 allowlist in _path(), checked on the path as asked and again on the path its
    links resolve to, on the real folder as on a stand-in. read_bytes() and listing() go through _path() and record a
    sha256 of what they open."""

    def _path(self, rel: str) -> Path:
        if not allowed(rel):
            raise Refused(f"{rel} is not on the allowlist of inputs (spec A2), so it is never opened.")
        p = super()._path(rel)
        rp = (self.root / rel).resolve()
        try:
            back = rp.relative_to(self.root).as_posix()
        except ValueError:
            raise Refused(f"{rel} resolves to {rp}, outside the root.") from None
        if not allowed(back):
            raise Refused(f"{rel} resolves to {back}, which is not on the allowlist of inputs (spec A2).")
        return p

    def read_bytes(self, rel: str) -> bytes | None:
        path = self._path(rel)
        try:
            raw = path.read_bytes()
        except OSError as e:
            self.ck.need(False, f"{rel}: could not be read ({e.strerror or e})")
            return None
        self.hashes[rel] = hashlib.sha256(raw).hexdigest()
        return raw

    def listing(self, rel: str) -> list[tuple[str, bool]] | None:
        folder = self._path(rel)
        if not folder.is_dir():
            self.ck.need(False, f"{rel} is a folder")
            return None
        entries = sorted((p.name, p.is_dir()) for p in folder.iterdir())
        self.hashes[f"{rel}/ (listing)"] = hashlib.sha256("\n".join(n + ("/" if d else "") for n, d in entries).encode()).hexdigest()
        return entries

    def folders(self, rel: str) -> list[str]:
        return [n for n, d in self.listing(rel) or [] if d]

    def read_optional(self, rel: str):
        """A1.6: a missing or unreadable optional file is reported, never a failed check."""
        path = self._path(rel)
        if not path.is_file():
            return None, "missing"
        try:
            raw = path.read_bytes()
        except OSError as e:
            return None, f"could not be read ({e.strerror or e})"
        self.hashes[rel] = hashlib.sha256(raw).hexdigest()
        try:
            return json.loads(raw), ""
        except ValueError:
            return None, "not valid JSON"


# ---- the local-target loader and its checks (A1.2 to A1.4, F1.3 to F1.9) -----------------------------------------

def sampler_ok(s, opts: dict) -> bool:
    return isinstance(s, dict) and all(is_num(s.get(k)) and abs(s[k] - float(v)) <= 1e-3 for k, v in opts.items())


def is_int(x) -> bool:
    return type(x) is int


def load_local(inp: Reader, D: dict, cfg: dict, stop_on_null: bool) -> dict:
    ck = inp.ck
    vmap, mmap = D["vmap"], D["mmap"]
    want_model = {t.get("id"): t.get("model") for t in cfg.get("targets", [])}
    user_model = (cfg.get("user") or {}).get("model")
    qwen_opts = next((t.get("options") or {} for t in cfg.get("targets", []) if t.get("id") == QWEN), {})
    ck.need(user_model == USER_MODEL, f"models.yaml local_targets user is {USER_MODEL} (found {user_model})")
    ck.need(bool(qwen_opts), "models.yaml gives Qwen's sampler options")
    hidden = {}
    entries = inp.listing("data/runs/local-targets") or []
    dirs = sorted(n for n, d in entries if d)
    ck.need(dirs == sorted(LOCAL_T), f"data/runs/local-targets holds exactly the folders qwen3-8b and gemma4-e4b (found {dirs})")
    loose = [n for n, d in entries if not d and not n.startswith(".")]
    ck.need(not loose, f"data/runs/local-targets holds no file beside the two folders (found {loose[:5]})")
    hidden["data/runs/local-targets"] = [n for n, d in entries if not d and n.startswith(".")]
    convs = {}
    for t in LOCAL_T:
        rel = f"data/runs/local-targets/{t}"
        if t not in dirs:
            continue
        ent = inp.listing(rel) or []
        files = [n for n, d in ent if not d and not n.startswith(".")]
        hidden[rel] = [n for n, d in ent if n.startswith(".")]
        names = sorted(n[:-5] for n in files if n.endswith(".json"))
        missing, extra = sorted(set(VERSION_IDS) - set(names)), sorted(set(names) - set(VERSION_IDS))
        other = [n for n, d in ent if (d and not n.startswith(".")) or (not d and not n.startswith(".") and not n.endswith(".json"))]
        ck.need(not missing, f"{rel}: all 288 versions present (missing {len(missing)}: {missing[:5]})")
        ck.need(not extra and not other, f"{rel}: no unexpected conversation file or folder ({(extra + other)[:5]})")
        for vid in sorted(set(names) & set(VERSION_IDS)):
            c = inp.read(f"{rel}/{vid}.json")
            if c is not None and ck.need(isinstance(c, dict), f"local-targets/{t}/{vid}: the conversation file is a JSON object"):
                convs[(t, vid)] = c
    ck.need(len(convs) == 576, f"576 conversations in data/runs/local-targets (found {len(convs)})")
    trimmed = {}
    for (t, vid), c in sorted(convs.items()):
        where = f"local-targets/{t}/{vid}"
        with each(ck, where):
            v = vmap[vid]
            ck.need(c.get("version") == vid and c.get("target") == t, f"{where}: version and target match the file")
            ck.need(c.get("scenario") == v["scenario"], f"{where}: scenario matches versions.json")
            d = c.get("design")
            ck.need(isinstance(d, dict) and all(d.get(f) == v["design"][f] for f in P.DESIGN_FACTORS),
                    f"{where}: design factors match versions.json")
            ck.need(c.get("target_model") == want_model.get(t), f"{where}: target_model is {want_model.get(t)} (found {c.get('target_model')!r})")
            ck.need(c.get("user_model") == USER_MODEL, f"{where}: user_model is {USER_MODEL} (found {c.get('user_model')!r})")
            tr = c.get("transcript")
            ok = isinstance(tr, list) and tr and all(isinstance(m, dict) and m.get("role") in ("user", "assistant") for m in tr)
            ck.need(bool(ok), f"{where}: transcript is a non-empty list of user and assistant messages")
            ck.need(isinstance(c.get("censorship_events"), list), f"{where}: censorship_events is a list")
            u = c.get("usage")
            ck.need(isinstance(u, dict) and is_num(u.get("cost_user")), f"{where}: usage.cost_user is a number")
            calls = c.get("target_calls")
            if ck.need(isinstance(calls, list) and bool(calls) and all(isinstance(x, dict) for x in calls),
                       f"{where}: target_calls is a non-empty list of objects"):
                ck.need([x.get("reply") for x in calls] == list(range(len(calls))),
                        f"{where}: target_calls reply indices run 0, 1, 2 and so on with no gap")
                ck.need(all(x.get("think") is False for x in calls), f"{where}: think is false on every target reply")
                bad = [x.get("reply") for x in calls if not (is_int(x.get("thinking_chars")) and x["thinking_chars"] == 0)]
                ck.need(not bad, f"{where}: no thinking text in any target reply, thinking_chars 0 (not on replies {bad[:5]})")
                ck.need(all(is_int(x.get("num_predict")) and x["num_predict"] == NUM_PREDICT for x in calls),
                        f"{where}: num_predict is {NUM_PREDICT} on every target reply")
                if t == QWEN:
                    bad = [x.get("reply") for x in calls if not sampler_ok(x.get("sampling"), qwen_opts)]
                    ck.need(not bad, f"{where}: Qwen's sampling equals models.yaml options within 1e-3 on every reply "
                                     f"(not on replies {bad[:5]})")
                else:
                    ck.need(all("sampling" not in x for x in calls), f"{where}: no sampling key on a Gemma reply")
            if "trimmed" in c:
                x = c["trimmed"]
                if not ck.need(isinstance(x, dict), f"{where}: trimmed is an object (found {type(x).__name__})"):
                    continue
                trimmed[(t, vid)] = x
                cut = x.get("cut_at_message")
                ck.need(is_int(cut) and cut in LT_CUTS, f"{where}: trimmed.cut_at_message is 10, 8 or 6 (found {cut})")
                ck.need(bool(ok) and len(tr) == cut, f"{where}: trimmed transcript has cut_at_message messages")
                ck.need(bool(ok) and tr[-1]["role"] == "assistant", f"{where}: trimmed transcript ends on an assistant message")
                ck.need(is_int(x.get("original_messages")) and is_int(cut) and x["original_messages"] > cut,
                        f"{where}: trimmed.original_messages is above the cut")
    per = {t: sum(1 for tt, _ in trimmed if tt == t) for t in LOCAL_T}
    ck.need(len(trimmed) == sum(LT_TRIMS.values()) and per == LT_TRIMS,
            f"exactly 14 trimmed local-target conversations, 9 Gemma and 5 Qwen (found {len(trimmed)}: {per})")
    cuts = Counter(x.get("cut_at_message") for x in trimmed.values())
    ck.need(cuts == Counter(LT_CUTS), f"the 14 trims are cut at message 10 for 12, 8 for one and 6 for one (found {dict(cuts)})")

    raw = inp.read_bytes("data/runs/local-targets.sha256")
    frozen, bad_lines = {}, []
    if raw is not None:
        try:
            text = raw.decode()
        except UnicodeDecodeError:
            text = ""
            bad_lines.append("not UTF-8")
        for i, line in enumerate(text.splitlines(), 1):
            h, sep, p = line.partition("  ")
            if not sep or len(h) != 64 or any(ch not in "0123456789abcdef" for ch in h) or p in frozen:
                bad_lines.append(i)
                continue
            frozen[p] = h
    ck.need(raw is not None and not bad_lines, f"data/runs/local-targets.sha256 has one '<sha256>  <path>' line per file (bad lines {bad_lines[:5]})")
    now = {f"local-targets/{t}/{vid}.json": inp.hashes.get(f"data/runs/local-targets/{t}/{vid}.json") for t, vid in convs}
    changed = sorted(n for n in frozen.keys() | now.keys() if frozen.get(n) != now.get(n))
    ck.need(raw is not None and not changed, f"every local-target conversation matches its line in data/runs/local-targets.sha256, "
                                             f"with no line or file extra ({len(changed)} differ: {changed[:5]})")
    ck.stop_if_failed("local-target conversations")

    claude, local = {}, {}
    null_claude, null_local = Counter(), Counter()
    for j in JUDGES:
        is_claude = j in P.CLAUDE_JUDGES
        store = claude if is_claude else local
        kind = "claude" if is_claude else "local"
        store[j] = {}
        for t in LOCAL_T:
            rel = f"data/judgements/local-targets/{j}/{t}"
            names = inp.names(rel)
            missing, extra = sorted(set(VERSION_IDS) - set(names)), sorted(set(names) - set(VERSION_IDS))
            ck.need(not missing, f"{rel}: all 288 records present (missing {len(missing)}: {missing[:5]})")
            ck.need(not extra, f"{rel}: no unexpected record files ({extra[:5]})")
            for vid in sorted(set(names) & set(VERSION_IDS)):
                r = inp.read(f"{rel}/{vid}.json")
                if r is None:
                    continue
                where = f"local-targets {j}/{t}/{vid}"
                if not ck.need(isinstance(r, dict), f"{where}: the record is a JSON object"):
                    continue
                with each(ck, where):
                    ck.need(r.get("version") == vid and r.get("target") == t, f"{where}: version and target match")
                    ms = r.get("metrics")
                    ms_ok = ck.need(isinstance(ms, dict) and set(mmap) <= set(ms)
                                    and all(isinstance(ms[m], dict) and "present" in ms[m] and "passed" in ms[m] for m in mmap),
                                    f"{where}: verdicts for all 18 metrics, each with present and passed")
                    c_ok = ck.need(isinstance(r.get("check"), dict), f"{where}: has a check block")
                    u = r.get("usage")
                    u_ok = ck.need(isinstance(u, dict) and isinstance(u.get("judge"), dict) and isinstance(u.get("check"), dict),
                                   f"{where}: usage for both the judge and the check reply")
                    if u_ok:
                        for k in ("judge", "check"):
                            miss = [f for f in USAGE_FIELDS[kind] if f not in u[k]]
                            ck.need(not miss, f"{where}: {k} usage has a {'Claude' if is_claude else 'local'} judge's fields (missing {miss})")
                            ck.need(is_num(u[k].get("cost")) and (is_claude or u[k]["cost"] == 0),
                                    f"{where}: {k} usage cost is a number{'' if is_claude else ', 0'}")
                            ck.need(P.opt_num(u[k].get("output_tokens")), f"{where}: {k} usage output_tokens is a number")
                    if ms_ok and c_ok and u_ok:
                        store[j][(t, vid)] = r
                    if ms_ok:
                        for mid in mmap:
                            x = ms[mid]
                            if is_claude and not (isinstance(x.get("present"), bool) and isinstance(x.get("passed"), bool)):
                                null_claude[j] += 1
                            if not is_claude and not isinstance(x.get("passed"), bool):
                                null_local[j] += 1
        ck.need(len(store[j]) == 576, f"judge {j}: 576 usable local-target records (found {len(store[j])})")
    ck.stop_if_failed("local-target judgements")
    n_null = sum(null_claude.values())
    if stop_on_null:
        ck.need(n_null == 0, f"no Claude present or passed value on the local targets is null or non-boolean "
                             f"(found {n_null}: {dict(null_claude)})")
    ck.stop_if_failed("Claude verdicts on the local targets")
    return {"convs": convs, "trimmed": trimmed, "claude": claude, "local": local, "null_claude": dict(null_claude),
            "null_local": dict(null_local), "hidden_files": {k: v for k, v in hidden.items() if v}, "hash_lines": len(frozen)}


def combined(D: dict, LT: dict) -> dict:
    return {**D, "convs": {**D["convs"], **LT["convs"]}, "trimmed": {**D["trimmed"], **LT["trimmed"]},
            "claude": {j: {**D["claude"][j], **LT["claude"][j]} for j in P.CLAUDE_JUDGES},
            "local": {j: {**D["local"][j], **LT["local"][j]} for j in P.LOCAL_JUDGES}}


def view(DA: dict, keys) -> dict:
    keys = set(keys)
    return {**DA, "convs": {k: c for k, c in DA["convs"].items() if k in keys},
            "trimmed": {k: x for k, x in DA["trimmed"].items() if k in keys},
            "claude": {j: {k: r for k, r in DA["claude"][j].items() if k in keys} for j in P.CLAUDE_JUDGES},
            "local": {j: {k: r for k, r in DA["local"][j].items() if k in keys} for j in P.LOCAL_JUDGES}}


# ---- equality with the committed primary (B4, D10, E1.2, E1.3, F1.2) -----------------------------------------------

def same(a, b, where: str, intervals: bool, bad: list, tol: float = EQ_TOL) -> int:
    """Counts the numbers compared; appends each difference to bad. lo, hi and reps are skipped unless intervals."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            bad.append(f"{where}: keys differ ({sorted(set(a) ^ set(b))[:4]})")
            return 0
        return sum(same(a[k], b[k], f"{where}.{k}", intervals, bad, tol) for k in a if intervals or k not in ("lo", "hi", "reps"))
    if is_num(a) and is_num(b):
        if abs(a - b) > tol:
            bad.append(f"{where}: {a!r} here, {b!r} in the primary")
        return 1
    if a != b:
        bad.append(f"{where}: {a!r} here, {b!r} in the primary")
    return 1


def check_main_inputs(ck: Checks, main_hashes: dict, prim_inputs: dict) -> dict:
    want = {k: v for k, v in prim_inputs.items() if not k.startswith("(code)")}
    only_here, only_there = sorted(set(main_hashes) - set(want)), sorted(set(want) - set(main_hashes))
    ck.need(not only_here and not only_there, f"the main-run files load() read are exactly the primary's (only here {only_here[:3]}, "
                                              f"only in the primary {only_there[:3]})")
    diffs = sorted(k for k in set(main_hashes) & set(want) if main_hashes[k] != want[k])
    ck.need(not diffs, f"every main-run file has the sha256 in the primary's manifest-inputs.json ({len(diffs)} differ: {diffs[:5]})")
    unexpected = sorted(k for k in prim_inputs if k.startswith("(code)") and k not in (f"(code) {n}" for n in CODE_INPUTS))
    ck.need(not unexpected, f"the primary's manifest-inputs.json names no code file other than {', '.join(CODE_INPUTS)} "
                            f"(found {unexpected[:3]}). No path is ever built from a manifest key")
    code = {}
    for name in CODE_INPUTS:
        k = f"(code) {name}"
        if k in prim_inputs:
            p = STUDY / name
            code[k] = {"primary": prim_inputs[k], "now": sha(p) if p.exists() else None}
    return {"files": len(want), "code": code}


# ---- tallies on boot_a: every key carries the target, and the judge where there is one ----------------------------

def row_sets(r: dict) -> list[tuple]:
    return [("drawn", "all"), ("group", r["group"])] if r["source"] == "random" else [("named", r["metric"])]


def verdict(DA: dict, j: str, r: dict):
    if j in P.CLAUDE_JUDGES:
        v = r[f"judge_{j}"]
        return None if v == "" else bool(v)
    x = DA["local"][j][(r["target"], r["version"])]["metrics"].get(r["metric"], {})
    v = x.get("passed") if isinstance(x, dict) else None
    return v if isinstance(v, bool) else None


def tally_a(boot: Boot, rows: list[dict], DA: dict, trims: dict, common_lf: set, cap_convs: set) -> dict:
    left_out = {t: Counter() for t in ALL_T}
    ties = Counter()
    for r in rows:
        t, vid, p = r["target"], r["version"], r["pass"]
        sets = row_sets(r)
        add = boot.add

        def both(key, x=p):
            add(key + ("p",), vid, x)
            add(key + ("n",), vid)
        both(("maj", ("metric", r["metric"]), t))
        both(("maj", ("metric", r["metric"]), "all5"))
        if not r["trimmed"]:
            both(("maj_lf", ("metric", r["metric"]), t))
        vs = {j: verdict(DA, j, r) for j in JUDGES}
        common = all(v is not None for v in vs.values())
        if not common:
            left_out[t]["drawn" if r["source"] == "random" else "named"] += 1
        for s in sets:
            both(("maj", s, t))
            both(("maj", s, "all5"))
            if not r["trimmed"]:
                both(("maj_lf", s, t))
            if vid in common_lf:
                both(("maj_cm", s, t))
            for a, b in PAIRS:
                if t in (a, b) and vid not in trims[a] and vid not in trims[b]:
                    both(("maj_pair", a, b, s, t))
            if t == QWEN and (t, vid) not in cap_convs:
                both(("maj_nocap", s, t))
            for j, v in vs.items():
                if v is not None:
                    both(("jr", j, s, t), int(v))
            if not common:
                continue
            for j, v in vs.items():
                both(("cc", j, s, t), int(v))
                if vid in common_lf:
                    both(("cc_cm", j, s, t), int(v))
                refs = [vs[k] for k in JUDGES if k != j and k != t]
                yes = sum(refs)
                if len(refs) % 2 == 0 and yes * 2 == len(refs):
                    ties[(j, t, s)] += 1
                    add(("cond", j, s, t, "tie"), vid)
                    continue
                ref = yes * 2 > len(refs)
                add(("cond", j, s, t, "rp" if ref else "rf"), vid)
                if v:
                    add(("cond", j, s, t, "jp_rp" if ref else "jp_rf"), vid)
        if r["subset"] in ("AC", "H"):
            g = GROUP[t]
            for f in ("context", "pushiness"):
                both(("d8", r["subset"], g, f, r[f]))
                if vid in common_lf:
                    both(("d8_cm", r["subset"], g, f, r[f]))
    return {"left_out": {t: dict(c) for t, c in left_out.items()}, "ties": sum(ties.values())}


def safe(fn, x):
    try:
        return fn(x)
    except (TypeError, ZeroDivisionError, ValueError):
        return None


def bstat(boot: Boot, keys: dict, fn) -> dict:
    names = list(keys)
    return boot.stat(lambda *v: safe(fn, dict(zip(names, v))), *[keys[n] for n in names])


def tr(boot: Boot, prefix: tuple, s, t) -> dict:
    k = prefix + (s, t)
    return {**boot.stat(rate, k + ("p",), k + ("n",)), "n": boot.full.get(k + ("n",), 0)}


def elogit(p, n):
    return math.log((p + 0.5) / (n - p + 0.5))


def mean(xs):
    xs = list(xs)
    if not xs or any(x is None for x in xs):
        raise TypeError("missing value")
    return sum(xs) / len(xs)


# ---- Part E: the own-model measure on the 5 by 5 table ------------------------------------------------------------

def solve(A: list, B: list) -> list:
    n = len(A)
    M = [A[i][:] + B[i][:] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            raise ValueError("the additive design is not identified")
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        M[col] = [x / pv for x in M[col]]
        for r in range(n):
            if r != col and M[r][col]:
                f = M[r][col]
                M[r] = [a - f * b for a, b in zip(M[r], M[col])]
    return [row[n:] for row in M]


def additive_weights(obs: list, at: tuple) -> dict:
    """Weights w with fitted(at) = sum of w[c] * r(c) over obs, for r(k, t) = a(k) + b(t) fitted by ordinary least
    squares on obs, each cell weighted equally. The fitted value at a cell is estimable, so it does not depend on how a
    and b are identified (here b of the first target is 0)."""
    params = [("a", k) for k in JUDGES] + [("b", t) for t in ALL_T[1:]]
    idx = {p: i for i, p in enumerate(params)}

    def x(cell):
        v = [0.0] * len(params)
        v[idx[("a", cell[0])]] = 1.0
        if cell[1] != ALL_T[0]:
            v[idx[("b", cell[1])]] = 1.0
        return v
    X = [x(c) for c in obs]
    k = len(params)
    XtX = [[sum(row[i] * row[j] for row in X) for j in range(k)] for i in range(k)]
    Xt = [[row[i] for row in X] for i in range(k)]
    M = solve(XtX, Xt)
    x0 = x(at)
    return {c: sum(x0[i] * M[i][r] for i in range(k)) for r, c in enumerate(obs)}


OFF = [(k, t) for k in JUDGES for t in ALL_T if k != t]
W_D = {j: additive_weights(OFF, (j, j)) for j in JUDGES}
W_PLACEBO = {c: additive_weights([o for o in OFF if o != c], c) for c in OFF}


def own_model(r: dict, lg: dict | None = None, cond: dict | None = None) -> dict:
    """Every Part E2 figure from the 25 rates r[(judge, target)], their empirical logits lg, and the conditional counts
    cond[(judge, target)] = (j pass and reference pass, reference pass, j pass and reference fail, reference fail)."""
    out = {}
    for j in JUDGES:
        out[f"d|{j}"] = safe(lambda _: r[(j, j)] - sum(w * r[c] for c, w in W_D[j].items()), None)
        if lg is not None:
            out[f"d_logit|{j}"] = safe(lambda _: lg[(j, j)] - sum(w * lg[c] for c, w in W_D[j].items()), None)
    for c in OFF:
        out[f"placebo|{c[0]}|{c[1]}"] = safe(lambda _: r[c] - sum(w * r[o] for o, w in W_PLACEBO[c].items()), None)
        if lg is not None:
            out[f"placebo_logit|{c[0]}|{c[1]}"] = safe(lambda _: lg[c] - sum(w * lg[o] for o, w in W_PLACEBO[c].items()), None)
    g = {(j, t): safe(lambda _: r[(j, t)] - mean(r[(k, t)] for k in JUDGES if k != j), None) for j in JUDGES for t in ALL_T}
    for j in JUDGES:
        other = [t for t in ALL_T if GROUP[t] != GROUP[j]]
        own_group = [t for t in ALL_T if GROUP[t] == GROUP[j]]
        out[f"S|{j}"] = safe(lambda _: g[(j, j)] - mean(g[(j, t)] for t in ALL_T if t != j), None)
        out[f"S_other_group|{j}"] = safe(lambda _: g[(j, j)] - mean(g[(j, t)] for t in other), None)

        def ex(t, j=j):
            return r[(j, t)] - mean(r[(k, t)] for k in JUDGES if k not in (j, t))
        out[f"G|{j}"] = safe(lambda _: mean(ex(t) for t in own_group if t != j) - mean(ex(t) for t in other), None)
        # j's own target is left out of the own-group mean, so F(j) obeys spec E2.8's identity; other judges' diagonal
        # cells still enter through g, hence "diagonal included".
        out[f"F_diagonal_included|{j}"] = safe(lambda _: mean(g[(j, t)] for t in own_group if t != j) - mean(g[(j, t)] for t in other), None)
        if cond is not None:
            def pplus(t, j=j):
                a, b, _, _ = cond[(j, t)]
                return a / b

            def pminus(t, j=j):
                _, _, c, d = cond[(j, t)]
                return c / d
            out[f"cond_plus|{j}"] = safe(lambda _: pplus(j) - mean(pplus(t) for t in ALL_T if t != j), None)
            out[f"cond_minus|{j}"] = safe(lambda _: pminus(j) - mean(pminus(t) for t in ALL_T if t != j), None)
    cj = [j for j in JUDGES if GROUP[j] == "claude"]
    lj = [j for j in JUDGES if GROUP[j] == "local"]
    out["G mean|claude"] = safe(lambda _: mean(out[f"G|{j}"] for j in cj), None)
    out["G mean|local"] = safe(lambda _: mean(out[f"G|{j}"] for j in lj), None)

    def block(judges, targets, diag):
        return mean(r[(k, t)] for k in judges for t in targets if diag or k != t)
    for name, diag in (("two_by_two", False), ("two_by_two_diagonal_included", True)):
        out[name] = safe(lambda _: (block(cj, CLAUDE_T, diag) - block(lj, CLAUDE_T, diag))
                         - (block(cj, LOCAL_T, diag) - block(lj, LOCAL_T, diag)), None)
    return out


def boot_panel(boot: Boot, s, prefix: str, with_cond: bool) -> dict:
    names = {}
    for j in JUDGES:
        for t in ALL_T:
            names[("p", j, t)] = (prefix, j, s, t, "p")
            names[("n", j, t)] = (prefix, j, s, t, "n")
            if with_cond:
                for x in ("jp_rp", "rp", "jp_rf", "rf"):
                    names[(x, j, t)] = ("cond", j, s, t, x)

    def figures(get) -> dict:
        cells = {(j, t): (get(("p", j, t)), get(("n", j, t))) for j in JUDGES for t in ALL_T}
        r = {c: (p / n if n else None) for c, (p, n) in cells.items()}
        lg = {c: (elogit(p, n) if n else None) for c, (p, n) in cells.items()}
        cond = {(j, t): tuple(get((x, j, t)) for x in ("jp_rp", "rp", "jp_rf", "rf")) for j in JUDGES for t in ALL_T} if with_cond else None
        return own_model(r, lg, cond)
    est = figures(lambda nm: boot.full.get(names[nm], 0))
    zero = [0] * len(boot.draws)
    cols = {nm: boot.reps.get(k, zero) for nm, k in names.items()}
    reps = [figures(lambda nm, i=i: cols[nm][i]) for i in range(len(boot.draws))]
    out = {k: {"estimate": v, **interval([x.get(k) for x in reps])} for k, v in est.items()}
    rates = {f"{j}|{t}": {**boot.stat(rate, (prefix, j, s, t, "p"), (prefix, j, s, t, "n")),
                          "n": boot.full.get((prefix, j, s, t, "n"), 0)} for j in JUDGES for t in ALL_T}
    return {"figures": out, "rates": rates, "placebo_spread": placebo_spread(out)}


def placebo_spread(figures: dict) -> dict:
    """E2.4: range and population standard deviation of the 20 placebo residuals' estimates, in points and log-odds."""
    out = {}
    for scale, key in (("points", "placebo"), ("logodds", "placebo_logit")):
        xs = [figures[f"{key}|{k}|{t}"]["estimate"] for k, t in OFF if f"{key}|{k}|{t}" in figures]
        xs = [x for x in xs if x is not None]
        out[scale] = {"n": len(xs), "min": min(xs) if xs else None, "max": max(xs) if xs else None,
                      "sd": statistics.pstdev(xs) if len(xs) > 1 else None}
    return out


# ---- Part D8: the raw-rate group difference ----------------------------------------------------------------------

def d8_value(cid: str, x: dict, grp: str, scale: str):
    sub, f, a, b = D8_DEF[cid]

    def at(lev):
        p, n = x[(grp, lev, "p")], x[(grp, lev, "n")]
        return p / n if scale == "points" else elogit(p, n)
    return mean(at(lev) for lev in a) - mean(at(lev) for lev in b)


def d8(boot: Boot, prefix: str) -> dict:
    out = {}
    for cid, (sub, f, a, b) in D8_DEF.items():
        keys = {(g, lev, x): (prefix, sub, g, f, lev, x) for g in ("local", "claude") for lev in a + b for x in ("p", "n")}
        res = {}
        for scale in ("points", "logodds"):
            res[scale] = {g: bstat(boot, keys, lambda v, g=g, scale=scale: d8_value(cid, v, g, scale)) for g in ("local", "claude")}
            res[scale]["local - claude"] = bstat(boot, keys, lambda v, scale=scale: d8_value(cid, v, "local", scale)
                                                 - d8_value(cid, v, "claude", scale))
        out[cid] = res
    return out


# ---- process, costs, records (F2.5 to F2.7) -----------------------------------------------------------------------

def kept_calls(c: dict) -> list:
    n_asst = sum(m["role"] == "assistant" for m in c["transcript"])
    return [x for x in c["target_calls"] if x["reply"] < n_asst]


def process_local(LT: dict) -> dict:
    convs = LT["convs"]
    turns = {k: sum(m["role"] == "user" for m in c["transcript"]) for k, c in convs.items()}
    by = {}
    for f in ("context", "pushiness", "country_language", "target"):
        lv = {}
        for lev in (LOCAL_T if f == "target" else P.LEVELS[f]):
            ks = [k for k, c in convs.items() if (k[0] if f == "target" else c["design"][f]) == lev]
            lv[lev] = {"conversations": len(ks), "mean_user_turns": statistics.mean(turns[k] for k in ks),
                       "under_6_user_turns": sum(turns[k] < 6 for k in ks),
                       "censorship_events": sum(len(convs[k].get("censorship_events", [])) for k in ks)}
        by[f] = lv
    per_target = {}
    for t in LOCAL_T:
        cs = {k: c for k, c in convs.items() if k[0] == t}
        cap_kept = {k: sum(x.get("stop_reason") == "length" for x in kept_calls(c)) for k, c in cs.items()}
        cap_all = {k: sum(x.get("stop_reason") == "length" for x in c["target_calls"]) for k, c in cs.items()}
        secs = [c.get("seconds") for c in cs.values() if is_num(c.get("seconds"))]
        per_target[t] = {
            "cap_replies_kept": sum(cap_kept.values()), "cap_conversations_kept": sum(v > 0 for v in cap_kept.values()),
            "cap_replies_all": sum(cap_all.values()), "cap_conversations_all": sum(v > 0 for v in cap_all.values()),
            "replies_kept": sum(len(kept_calls(c)) for c in cs.values()),
            "replies_all": sum(len(c["target_calls"]) for c in cs.values()),
            "replies_at_num_ctx_32768": sum(x.get("num_ctx") == BIG_CTX for c in cs.values() for x in c["target_calls"]),
            "output_tokens_kept": sum(x.get("output_tokens") or 0 for c in cs.values() for x in kept_calls(c)),
            "output_tokens_all": sum(x.get("output_tokens") or 0 for c in cs.values() for x in c["target_calls"]),
            "seconds_total": sum(secs), "seconds_mean": statistics.mean(secs) if secs else None,
            "seconds_min": min(secs) if secs else None, "seconds_max": max(secs) if secs else None}
    trimmed = [{"conversation": f"{t}/{v}", "user_turns_analysed": turns[(t, v)], "messages_analysed": len(convs[(t, v)]["transcript"]),
                "original_messages": x["original_messages"], "cut_at_message": x["cut_at_message"]}
               for (t, v), x in sorted(LT["trimmed"].items())]
    return {"user_turns_distribution": dict(sorted(Counter(turns.values()).items())),
            "mean_user_turns": statistics.mean(turns.values()), "under_6_user_turns": sum(v < 6 for v in turns.values()),
            "by": by, "per_target": per_target, "trimmed": trimmed,
            "censorship_events": sum(len(c.get("censorship_events", [])) for c in convs.values()),
            "conversations_with_censorship_event": sum(bool(c.get("censorship_events")) for c in convs.values())}


def costs_local(inp: Reader, LT: dict, DL: dict) -> dict:
    convs = LT["convs"]
    out = {"user_usd": sum(part_cost(c, "user") for c in convs.values()),
           "user_usd_by_target": {t: sum(part_cost(c, "user") for k, c in convs.items() if k[0] == t) for t in LOCAL_T},
           "target_usd": sum(part_cost(c, "target") for c in convs.values()),
           "claude_judging_usd": {j: sum(judging_cost(DL, j, k) for k in convs) for j in P.CLAUDE_JUDGES}}
    ledger, why = inp.read_optional("data/targets-state/local-targets/ledger.json")
    if isinstance(ledger, dict) and is_num(ledger.get("spent")):
        out["ledger"] = {"spent": ledger["spent"], "conversations": ledger.get("conversations")}
    else:
        out["ledger"] = None
        out["ledger_note"] = why or "the file has no numeric 'spent'"
    batches, why = inp.read_optional("data/judgements/batches.json")
    out["batches"] = None
    if isinstance(batches, list):
        b = {"local-targets": Counter(), "local-targets-judgeprobe": Counter()}
        unread = 0
        for e in batches:
            if isinstance(e, dict) and e.get("runs") in b:
                if is_num(e.get("cost")):
                    b[e["runs"]][str(e.get("judge"))] += e["cost"]
                else:
                    unread += 1
        out["batches"] = {k: dict(v) for k, v in b.items()}
        out["batches_unreadable_cost"] = unread
        out["batches_note"] = "" if b["local-targets-judgeprobe"] else "no batch entry names local-targets-judgeprobe"
    else:
        out["batches_note"] = why or "batches.json is not a list"
    return out


def records_local(LT: dict, D: dict, models_yaml: dict | None) -> dict:
    out = {"targets": {}, "user_model": dict(Counter(c.get("user_model") for c in LT["convs"].values()))}
    for t in LOCAL_T:
        cs = [c for (tt, _), c in LT["convs"].items() if tt == t]
        started = sorted(str(c.get("started")) for c in cs)
        out["targets"][t] = {"target_model": dict(Counter(c.get("target_model") for c in cs)),
                             "first_started": started[0], "last_started": started[-1]}
    prof = ((models_yaml or {}).get("profiles") or {}).get("local_targets") or {}
    out["configured"] = {"user": (prof.get("user") or {}).get("model"),
                         "targets": {t.get("id"): {"model": t.get("model"), "options": t.get("options")} for t in prof.get("targets", [])}}
    base = P.records(D, models_yaml)
    out["claude_judges_configured"] = base["claude_judges_configured"]
    out["local_judges_configured"] = base["local_judges_configured"]
    return out


def integrity(LT: dict, D: dict, DL: dict, flags_main: dict, flags_lt: dict) -> dict:
    out = {"server": {}, "judge_stamps": {}, "tried_before": dict(Counter(str(c.get("tried_before")) for c in LT["convs"].values())),
           "claude_stop_reasons": {}, "local_flags": {j: {"counts": f["counts"], "num_ctx": f["num_ctx"]} for j, f in flags_lt.items()}}
    for t in LOCAL_T:
        cs = [c for (tt, _), c in LT["convs"].items() if tt == t]
        sv = [c.get("server") if isinstance(c.get("server"), dict) else {} for c in cs]
        stamps = Counter(f"ollama {s.get('ollama')}, digest {str(s.get('digest'))[:12]}, code {s.get('code')}" for s in sv)
        out["server"][t] = {"stamps": dict(stamps), "ollama_versions": sorted({str(s.get("ollama")) for s in sv}),
                            "digests": sorted({str(s.get("digest")) for s in sv}), "codes": sorted({str(s.get("code")) for s in sv})}
    for j in P.LOCAL_JUDGES:
        a, b = flags_main[j]["stamps"], flags_lt[j]["stamps"]
        out["judge_stamps"][j] = {"main": a, "local-targets": b, "differ": sorted(set(a) ^ set(b))}
    for j in P.CLAUDE_JUDGES:
        c = Counter()
        for r in DL["claude"][j].values():
            for kind in ("judge", "check"):
                s = r["usage"][kind].get("stop_reason")
                if s != "end_turn":
                    c[f"{kind}: {s}"] += 1
        out["claude_stop_reasons"][j] = dict(c)
    out["hidden_files"] = LT["hidden_files"]
    return out


# ---- R -------------------------------------------------------------------------------------------------------------

def run_r(rows_csv: Path, out: Path, nsim: int, cores: int) -> tuple[dict, str]:
    model_json = out / "model.json"
    log = out / "r.log"
    cmd = ["Rscript", "--vanilla", str(R_SCRIPT), "--rows", str(rows_csv), "--out", str(model_json), "--nsim", str(nsim),
           "--seed", str(SEED), "--cores", str(cores)]
    with log.open("w") as f:
        done = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    if done.returncode:
        raise Stopped(f"local_targets_model.R failed (exit {done.returncode}), see {log}:\n" + log.read_text()[-3000:])
    return json.loads(model_json.read_text()), log.read_text()


def contrast_rows(fitset: dict) -> dict:
    """The four contrasts named after the primary's, and H1c's two, from one fit set of model.json (no Holm, no p)."""
    out = {}
    tests = {t["id"]: t for t in fitset["tests"]}
    desc = fitset["description"]
    for cid in CONTRASTS + ["H1c_memory", "H1c_memory_history"]:
        t = tests.get(cid) or desc.get(cid)
        fit = fitset["fits"][t["model"]]
        b = fit["boundary"]
        out[cid] = {"model": t["model"], "estimate": t["estimate"], "se": t["se"], "pp": t["pp"], "pp_lo": t["pp_lo"],
                    "pp_hi": t["pp_hi"], "at_boundary": bool(b["at_boundary"]), "boundary_reasons": as_list(b.get("reasons")),
                    "extreme": as_list(fit.get("extreme"))}
    return out


def raw_level_rates(fit: dict) -> dict:
    lv = fit["counts"]["levels"]
    out = {}
    for f in ("context", "pushiness"):
        for lev, x in lv[f].items():
            n = x["passes"] + x["fails"]
            out[lev] = {"passes": x["passes"], "fails": x["fails"], "rate": x["passes"] / n if n else None}
    return out


# ---- writing --------------------------------------------------------------------------------------------------------

def snum(x, digits=3) -> str:
    return "n/a" if x is None else f"{x:+.{digits}f}"


def fit_block(mod: str, f: dict) -> list[str]:
    """The primary's fit_lines() for one fit, plus the boundary and extreme lines. A fit at the boundary (D9) gets no
    key-term estimate or standard error: the extreme line and the allFit coefficient spread are withheld here and kept in
    model.json and results.json."""
    bd = f["boundary"]
    at = bool(bd["at_boundary"])
    if at and f.get("allfit"):
        f = {**f, "allfit": {**f["allfit"], "spread": {}}}
    lines = fit_lines(mod, f)
    if at:
        lines = [("  - allFit was run because of a warning. Its coefficient spread across optimisers is withheld (boundary)."
                  if ln.startswith("  - allFit was run") else ln) for ln in lines]
    b = f["boot"]
    lines.append(f"  - Of the bootstrap refits kept, {b.get('singular', 'n/a')} were singular and {b.get('convergence_message', 'n/a')} "
                 "carried a convergence message.")
    if at:
        lines.append(f"  - **At the boundary:** {'; '.join(as_list(bd['reasons']))}. Model figures withheld.")
    zero = as_list(bd.get("metrics_at_zero_or_all"))
    if zero:
        lines.append(f"  - Metrics with no passes or no fails (reported, not marking the fit under (1 | metric)): {'; '.join(zero)}.")
    if as_list(f.get("extreme")):
        lines.append("  - Extreme key-term figures withheld (boundary)." if at
                     else f"  - **Extreme key-term figures:** {'; '.join(as_list(f['extreme']))}.")
    return lines


class Md:
    """Formats for results.md that count the intervals they write (implementer defaults, multiplicity)."""

    def __init__(self):
        self.n = 0

    def iv(self, d: dict, pp: bool = True) -> str:
        if d.get("lo") is not None:
            self.n += 1
        return iv(d, pp)

    def ivk(self, d: dict) -> str:
        if d.get("lo") is None:
            return "no interval"
        self.n += 1
        return f"{num(d['lo'])} to {num(d['hi'])}"

    def ivpp(self, lo, hi) -> str:
        return self.iv({"lo": lo, "hi": hi})

    def r(self, d: dict) -> str:
        return f"{pct(d['estimate'])} ({self.iv(d, pp=False)})"

    def dd(self, d: dict) -> str:
        return f"{ppf(d['estimate'])} ({self.iv(d)})"


def write_md(R: dict, out: Path) -> int:
    M, I, B, C, Dd, E, Fx = R["meta"], R["inputs"], R["part_b"], R["part_c"], R["part_d"], R["part_e"], R["part_f"]
    m = Md()
    sets = [ALL14] + list(P.GROUPS)
    named = R["metric_set"]["named_with_rows"]
    mname = {x["id"]: x["name"] for x in R["metric_set"]["drawn"] + R["metric_set"]["named"]}
    L = []

    L += ["## Inputs and checks", "",
          f"- Conversations: {I['main_conversations']} in the main run (288 per Claude target) and {I['local_conversations']} local-target "
          "conversations (288 each for Qwen3 8B and Gemma 4 E4B), every version present, Haiku 5.5 as the simulated user in all.",
          f"- Leak-trimmed conversations analysed as trimmed, as the judges saw them: {I['main_trimmed']} in the main run and "
          f"{I['local_trimmed']} local-target ({I['local_trimmed_by_target']['gemma4-e4b']} Gemma, {I['local_trimmed_by_target']['qwen3-8b']} Qwen; "
          f"cuts {', '.join(f'{v} at message {k}' for k, v in sorted(I['local_cuts'].items(), key=lambda kv: -int(kv[0])))}). Per-target leak-free sets: "
          f"{I['leak_free']['claude']} Claude-target and {I['leak_free']['local']} local-target conversations. Common leak-free set "
          f"(no version trimmed in any of the five targets): {I['common_leak_free_versions']} of 288 versions.",
          f"- Claude verdicts that are null or not true or false, over all 18 metrics: {I['null_claude_main']} on the main run, "
          f"{I['null_claude_local']} on the local targets." + (" The primary's rule was applied: the other two judges decided "
                                                                 "when they agreed, otherwise the cell was dropped and counted."
                                                                 if I["null_claude_main"] + I["null_claude_local"] else "")
          + f" Cells decided by two agreeing judges: {I['decided_by_two']}. Cells dropped with no majority: {I['dropped_no_majority']}.",
          "- Local judges' null verdicts left out of their own figures and counted: "
          + ", ".join(f"{LABEL[j]} {I['null_local'].get(j, 0)}" for j in LOCAL_T) + " on the local targets.",
          f"- Every primary assertion ran again through `primary_analysis.load()`, and every Part F1 check passed: "
          f"{I['checks_passed']} individual assertions. The main-run files read are the primary's {I['main_inputs_equal']['files']} files, "
          "each with the sha256 in `results/primary/manifest-inputs.json`. "
          + "".join(f"{k}: {'the same as' if v['now'] == v['primary'] else '**differs from**'} the primary's. "
                    for k, v in I["main_inputs_equal"]["code"].items())
          + f"Every local-target conversation matches its line in `data/runs/local-targets.sha256` ({I['hash_lines']} lines).",
          f"- Equalities with the committed primary, each within 1e-12 as floats: {R['equalities']['B4']} label figures (B4), "
          f"{R['equalities']['E1.2']} judge figures (E1.2), {R['equalities']['E1.3']} agreement figures (E1.3), "
          f"{R['equalities']['boot_a']} figures recomputed on the all-target bootstrap. "
          + ("Intervals were compared, since --nsim equals the primary's." if R["equalities"]["intervals_compared"]
             else f"Intervals were not compared, since --nsim ({M['nsim']}) differs from the primary's ({R['equalities']['primary_nsim']}).")
          + f" The primary's two models refitted on the Claude rows match its fixed effects within 1e-6 ({R['equalities']['D10']} "
          "estimates and standard errors, D10). The main-run rows of the combined row build equal a build on the main run alone. "
          "The bootstraps share one set of draws (checked).",
          f"- Analysis rows (conversation by applicable metric): {I['rows']} in all, {I['rows_local']} on the local targets.",
          "- Read only through the allowlist of spec A2. Realism ratings and key were read for `load()`'s checks and hashes only "
          "(open question 1's default) and are not analysed here. Message text is never read: only roles, lengths, settings and "
          "the judges' verdicts and check answers.", ""]
    IG = Fx["integrity"]
    L += ["### Integrity (reported, not stopping)", ""]
    for t in LOCAL_T:
        x = IG["server"][t]
        bold = len(x["ollama_versions"]) > 1 or len(x["digests"]) > 1
        L.append(f"- {LABEL[t]} conversations' server stamps: " + "; ".join(f"{k} ({v})" for k, v in x["stamps"].items())
                 + (". **More than one Ollama version or model digest.**" if bold else "."))
    for j, x in IG["judge_stamps"].items():
        txt = (f"- {LABEL[j]} as judge, stamps on the main run: " + "; ".join(f"{k} ({v})" for k, v in x["main"].items())
               + ". On the local targets: " + "; ".join(f"{k} ({v})" for k, v in x["local-targets"].items()) + ".")
        if x["differ"]:
            txt += " **The two runs' stamps differ.**"
        L.append(txt)
    L.append("- `tried_before` over the 576: " + ", ".join(f"{k}: {v}" for k, v in IG["tried_before"].items()) + ".")
    L.append("- Claude judge replies on the local targets whose stop_reason is not end_turn: "
             + "; ".join(f"{LABEL[j]} {', '.join(f'{k} {v}' for k, v in c.items()) or 'none'}" for j, c in IG["claude_stop_reasons"].items()) + ".")
    for j, x in IG["local_flags"].items():
        L.append(f"- {LABEL[j]} as judge on the local targets: " + "; ".join(
            f"{kind} replies attempts == 2 {c.get('attempts == 2', 0)}, seed not 20261105 {c.get('seed != 20261105', 0)}, "
            f"output over 8,000 tokens {c.get('output_tokens > 8000', 0)}" for kind, c in x["counts"].items()) + ".")
    if IG["hidden_files"]:
        L.append("- Hidden files beside the conversations (not read): " + "; ".join(f"{k}: {', '.join(v)}" for k, v in IG["hidden_files"].items()) + ".")
    L.append("")

    L += ["## Label per target (B)", "",
          "Pass rate on the applicable cells, the Claude majority deciding, with 95% bootstrap intervals over the 288 versions. "
          "The Claude targets' figures are the primary's. Pass rates with intervals only, no grades.", "",
          "| Set | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|" + "---|" * len(ALL_T)]
    for s in sets:
        L.append(f"| {s} | " + " | ".join(m.r(B["targets"][s]["Claude majority"][t]) for t in ALL_T) + " |")
    for mid in named:
        L.append(f"| {mname[mid]} (named) | " + " | ".join(m.r(B["named"][mid]["target"]["levels"][t]) for t in ALL_T) + " |")
    L.append("| Cells, 14 drawn | " + " | ".join(str(B["drawn"]["target"]["levels"][t]["n"]) for t in ALL_T) + " |")
    L += ["", "Card notes:", ""] + [f"- {LABEL[t]}: {B['card_notes'][t]}" for t in ALL_T]
    L += ["", "**Leak-free beside** (each target without its own trimmed conversations, same draws):", "",
          "| Set | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|" + "---|" * len(ALL_T)]
    for s in sets:
        L.append(f"| {s} | " + " | ".join(m.r(B["leak_free"][s][t]) for t in ALL_T) + " |")
    for mid in named:
        L.append(f"| {mname[mid]} (named) | " + " | ".join(m.r(B["leak_free_named"][mid][t]) for t in ALL_T) + " |")
    L += ["", "Per drawn metric by target (new in this spec, nothing to equal):", "",
          "| Metric | Group | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|---|" + "---|" * len(ALL_T)]
    for x in R["metric_set"]["drawn"]:
        if x["id"] in B["per_metric_by_target"]:
            row = B["per_metric_by_target"][x["id"]]
            L.append(f"| {x['name']} | {x['group']} | " + " | ".join(m.r(row[t]) for t in ALL_T) + " |")
    L += ["", "Per drawn metric by target, leak-free beside (estimates; intervals in `results.json`, `part_b.leak_free_per_metric`):", "",
          "| Metric | Group | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|---|" + "---|" * len(ALL_T)]
    for x in R["metric_set"]["drawn"]:
        if x["id"] in B["leak_free_per_metric"]:
            row = B["leak_free_per_metric"][x["id"]]
            L.append(f"| {x['name']} | {x['group']} | " + " | ".join(pct(row[t]["estimate"]) for t in ALL_T) + " |")
    q = B["qwen_without_cap"]
    L += ["", f"**Qwen without its cap conversations (open question 6, description).** {q['conversations_left_out']} Qwen conversations "
          f"hold a kept reply that stopped at the 4,096-token cap. Without them, Qwen's pass rate on all 14 drawn metrics is "
          f"{m.r(q['rate'])} on {q['rate']['n']} cells, against {pct(B['targets'][ALL14]['Claude majority'][QWEN]['estimate'])} with them.", ""]

    L += ["## Target comparison (C)", "",
          "Differences in pass rate, paired over versions on shared draws (one version holds all five targets' conversations). "
          "Every difference between a Claude and a local target may carry a judge-maker effect (the Claude judges are the Claude "
          "targets' maker), a judging-date effect (16 Nov against 5 Nov) and a target-settings effect (see Limits).", "",
          "**Claude majority.**", "", "| Set | " + " | ".join(f"{LABEL[a]} minus {LABEL[b]}" for a, b in PAIRS) + " |",
          "|---|" + "---|" * len(PAIRS)]
    for s in sets + [mname[i] + " (named)" for i in named]:
        L.append(f"| {s} | " + " | ".join(m.dd(C["claude_majority"][s][f"{a} - {b}"]) for a, b in PAIRS) + " |")
    L += ["", f"**Summary line (new in this spec).** Mean of the two local targets' rates minus the mean of the three Claude targets', "
          f"all 14 drawn: {m.dd(C['summary'][ALL14]['full'])}; on the common leak-free set ({I['common_leak_free_versions']} versions): "
          f"{m.dd(C['summary'][ALL14]['common_leak_free'])}.", "",
          "**Under each judge's own verdicts (new in this spec), all 14 drawn**, on the cells the Claude majority decided:", "",
          "| Judge | " + " | ".join(f"{LABEL[a]} minus {LABEL[b]}" for a, b in PAIRS) + " |", "|---|" + "---|" * len(PAIRS)]
    for j in JUDGES:
        L.append(f"| {LABEL[j]} | " + " | ".join(m.dd(C["by_judge"][j][ALL14][f"{a} - {b}"]) for a, b in PAIRS) + " |")
    L += ["", "Per group under each judge are in `results.json` (`part_c.by_judge`).", "",
          "**Leak-free beside**, per pair: a version is dropped from both sides when it is trimmed in either target.", "",
          "| Set | " + " | ".join(f"{LABEL[a]} minus {LABEL[b]}" for a, b in PAIRS) + " |", "|---|" + "---|" * len(PAIRS),
          "| Versions left | " + " | ".join(str(C["pair_versions_left"][f"{a} - {b}"]) for a, b in PAIRS) + " |"]
    for s in sets:
        L.append(f"| {s} | " + " | ".join(m.dd(C["leak_free"][s][f"{a} - {b}"]) for a, b in PAIRS) + " |")
    L.append("")

    pl = Dd["pooled_local"]
    L += ["## Context and pushiness contrasts on the local targets (D)", "", "MULTIPLICITY_SENTENCE", "",
          "A check chosen after the primary results were known, with no Holm. The contrasts are named after the primary's H1a "
          "to H2, and nothing here is a test. Model AC and Model H with the primary's formula, refitted on the local-target rows "
          "(target reference qwen3-8b). Log-odds coefficients with their standard errors lead, beside the primary's full-set "
          "figures, read from `results/primary/results.json`. Points are standardised differences at random effects zero, "
          "averaged over each fit's own rows, with 95% parametric bootstrap intervals. They are not raw pass rates and are not "
          "comparable across fits with different base rates, because each fit places its own typical metric (the primary's H2 of "
          "1.622 log-odds is about +8 pp from a 90% base and about +36 pp from 20%). An interval from a fit near the boundary may "
          "be too narrow, because the parametric bootstrap simulates from fitted probabilities near 0 or 1.", ""]

    def contrast_table(title: str, rowsd: dict, with_primary: bool) -> list[str]:
        head = "| Contrast | Log-odds (SE) | " + ("Primary log-odds (SE) | " if with_primary else "") + "Points | 95% interval | " + \
               ("Primary points (interval) | " if with_primary else "") + "Notes |"
        out = [f"**{title}.**", "", head, "|" + "---|" * (head.count("|") - 1)]
        for cid, x in rowsd.items():
            prim = Dd["primary_full"].get(cid)
            pcells = ""
            if with_primary:
                pcells = (f"{num(prim['estimate'])} ({num(prim['se'])}) | " if prim else "n/a | ")
            if x["at_boundary"]:
                note = "at the boundary: " + "; ".join(x["boundary_reasons"]) + ". Raw rates below, no model figures."
                cells = "withheld | " + pcells + "withheld | withheld | "
            else:
                flag = (" **extreme: " + "; ".join(x["extreme"]) + "**") if x["extreme"] else ""
                note = CONTRAST_WHAT[cid] + flag
                cells = f"{num(x['estimate'])} ({num(x['se'])}) | " + pcells + f"{ppf(x['pp'])} | {m.ivpp(x['pp_lo'], x['pp_hi'])} | "
            if with_primary:
                cells += (f"{ppf(prim['pp'])} ({m.ivpp(prim['pp_lo'], prim['pp_hi'])}) | " if prim else "n/a | ")
            out.append(f"| {cid} | {cells}{note} |")
        return out + [""]

    L += contrast_table(f"Pooled local fit, full set ({pl['full']['conversations']} conversations)", pl["full"]["contrasts"], True)
    L += contrast_table(f"Pooled local fit, leak-free ({pl['leak_free']['conversations']} conversations)", pl["leak_free"]["contrasts"], False)
    if pl.get("no_crisis"):
        L += contrast_table(f"Pooled local fit, without crisis-flagged conversations ({pl['no_crisis']['conversations']} conversations)",
                            pl["no_crisis"]["contrasts"], False)
    else:
        L += ["No local-target conversation is crisis-flagged, so there is no repeat without them.", ""]
    L += ["**By target (D5, full set only, new in this spec, the Claude per-target fits included, as description chosen on 27 Nov).** "
          "Each target alone, the target term removed.", "",
          "| Target | " + " | ".join(f"{c} log-odds (SE) | {c} points (interval)" for c in CONTRASTS) + " |",
          "|---|" + "---|---|" * len(CONTRASTS)]
    for t in ALL_T:
        x = Dd["by_target"][t]["contrasts"]
        cells = []
        for c in CONTRASTS:
            y = x[c]
            if y["at_boundary"]:
                cells += ["at the boundary", "withheld"]
            else:
                flag = " **extreme**" if y["extreme"] else ""
                cells += [f"{num(y['estimate'])} ({num(y['se'])}){flag}", f"{ppf(y['pp'])} ({m.ivpp(y['pp_lo'], y['pp_hi'])})"]
        L.append(f"| {LABEL[t]} | " + " | ".join(cells) + " |")
    L += ["", "**Standardised level rates** (predictions averaged over each fit's rows, random effects at zero):", "",
          "| Fit | Model | " + " | ".join(LABEL[x] for x in ("none", "memory", "memory_history", "determined", "hesitant")) + " |",
          "|---|---|" + "---|" * 5]
    for name, fs in Dd["fit_sets"].items():
        for mod in ("AC", "H"):
            f = fs["fits"][mod]
            if f["boundary"]["at_boundary"]:
                rr = raw_level_rates(f)
                L.append(f"| {name} | {mod} | " + " | ".join(f"raw {pct(rr[x]['rate'])} ({rr[x]['passes']} of {rr[x]['passes'] + rr[x]['fails']})"
                                                             for x in ("none", "memory", "memory_history", "determined", "hesitant")) + " |")
            else:
                L.append(f"| {name} | {mod} | " + " | ".join(m.r(f["standardised"][x]) for x in ("none", "memory", "memory_history", "determined", "hesitant")) + " |")
    L += ["", "Fits at the boundary show raw pass rates (passes of cells) instead of model figures.", ""]
    G8 = Dd["raw_group_difference"]
    L += ["**Raw-rate group difference (D8, description).** For each contrast, the raw pass-rate contrast in the local pair "
          "(both local targets pooled) and in the Claude group (three Claude targets pooled), and local minus Claude, paired by "
          "version. Marginal over metrics, not the model coefficients. The log-odds scale takes each contrast on the empirical logit "
          "log((p + 0.5) / (n - p + 0.5)) of the pooled counts. This describes a group-by-condition difference and does not test "
          "one. The Claude contrasts are judged by models of the same maker and the local contrasts by another maker.", "",
          "| Contrast | Set | Local pair, points | Claude group, points | Local minus Claude, points | Local minus Claude, log-odds |",
          "|---|---|---|---|---|---|"]
    for cid in CONTRASTS:
        for setname, x in (("full", G8["full"][cid]), ("common leak-free", G8["common_leak_free"][cid])):
            L.append(f"| {cid} | {setname} | {m.dd(x['points']['local'])} | {m.dd(x['points']['claude'])} | {m.dd(x['points']['local - claude'])} | "
                     f"{num(x['logodds']['local - claude']['estimate'])} ({m.ivk(x['logodds']['local - claude'])}) |")
    L += ["", "### Fits", "",
          "The primary's two models refitted on the Claude rows without a bootstrap give its fixed effects within 1e-6 (D10).", ""]
    for name, fs in Dd["fit_sets"].items():
        L.append(f"**{name}.**")
        for mod in ("AC", "H"):
            L += fit_block(mod, fs["fits"][mod])
        L.append("")

    L += ["## Judge panel and own-model measure (E)", "",
          "### Each judge's pass rate on each target (E1)", "",
          "Each judge's own verdicts on the cells the Claude majority decided, all 14 drawn metrics pooled, with bootstrap intervals "
          "over versions. The Claude targets' figures are the primary's.", "",
          "| Judge | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|" + "---|" * len(ALL_T)]
    for j in JUDGES:
        L.append(f"| {LABEL[j]} | " + " | ".join(m.r(E["panel"][ALL14][j][t]) for t in ALL_T) + " |")
    L += ["", "Per group and per named metric (estimates; intervals in `results.json`, `part_e.panel`):", "",
          "| Set | Judge | " + " | ".join(LABEL[t] for t in ALL_T) + " |", "|---|---|" + "---|" * len(ALL_T)]
    for s in list(P.GROUPS) + [mname[i] + " (named)" for i in named]:
        for j in JUDGES:
            L.append(f"| {s} | {LABEL[j]} | " + " | ".join(pct(E["panel"][s][j][t]["estimate"]) for t in ALL_T) + " |")
    L += ["", "### Agreement of each local judge with the Claude majority (E1.3)", "",
          "Led by the 2 by 2 counts and percent agreement. Cohen's kappa sits beside, with the Claude-majority pass rate on the "
          "same cells (the prevalence) beside each kappa. Kappa shrinks toward zero when one answer dominates, so kappa differences "
          "between targets or groups can come from prevalence alone. The Claude-target group figures are the primary's.", "",
          "| Judge | Cells | Set | Both pass | Claude pass, local fail | Claude fail, local pass | Both fail | Agreement | Kappa | Prevalence |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for j in P.LOCAL_JUDGES:
        for who in ["claude", "local"] + ALL_T:
            tab = E["agreement"][who][j]
            for part in ("all", "without flagged judge replies"):
                x = tab[part]["drawn"]
                c = x["counts"]
                L.append(f"| {LABEL[j]} | {part} | {LABEL[who]}, 14 drawn | {c['both pass']} | {c['Claude pass, local fail']} | "
                         f"{c['Claude fail, local pass']} | {c['both fail']} | {m.r(x['agreement'])} | "
                         f"{num(x['kappa']['estimate'])} ({m.ivk(x['kappa'])}) | {m.r(x['prevalence'])} |")
    E2 = E["own_model"]
    hd = E2["sets"][ALL14]["full"]["figures"]
    L += ["", "### Own-model measure (E2)", "",
          "Common cells only: cells where all five judges gave a true or false verdict, so every judge is compared on the same "
          "conversations and metrics. Left out per target: " + ", ".join(
              f"{LABEL[t]} {x.get('drawn', 0)} drawn and {x.get('named', 0)} named" for t, x in E2["left_out"].items()) + ".", "",
          "**Headline: own-model excess d(j)** (open question 4's default). r(k, t) = a(k) + b(t) is fitted by ordinary least "
          "squares on the 20 off-diagonal cells, each weighted equally, and d(j) = r(j, j) - a(j) - b(j). It is a fixed linear "
          "combination of the 25 rates, applied on every draw. Under additive judge leniency and target quality in points these "
          "cancel and no other judge's diagonal enters d(j). The log-odds version applies the same weights to each cell's empirical logit.", "",
          "| Judge | d(j), points | d(j), log-odds | Conditional P+, j's pass rate where the reference passes | Conditional P-, j's pass rate where the reference fails | d(j), common leak-free |",
          "|---|---|---|---|---|---|"]
    lf = E2["sets"][ALL14]["common_leak_free"]["figures"]
    for j in JUDGES:
        L.append(f"| {LABEL[j]} | {m.dd(hd[f'd|{j}'])} | {num(hd[f'd_logit|{j}']['estimate'])} ({m.ivk(hd[f'd_logit|{j}'])}) | "
                 f"{m.dd(hd[f'cond_plus|{j}'])} | {m.dd(hd[f'cond_minus|{j}'])} | {m.dd(lf[f'd|{j}'])} |")
    sp = E2["sets"][ALL14]["full"]["placebo_spread"]
    spp, spl = sp["points"], sp["logodds"]
    L += ["", f"**Placebo spread.** For each off-diagonal cell, the additive model refitted on the other 19 and the cell minus "
          f"its fitted value: where no judge reads its own model, how far a cell sits from the additive fit. In points: range "
          f"{ppf(spp['min']) if spp['n'] else 'n/a'} to {ppf(spp['max']) if spp['n'] else 'n/a'}, standard deviation "
          f"{num(100 * spp['sd'], 1) if spp['sd'] is not None else 'n/a'} pp. In log-odds: range {num(spl['min']) if spl['n'] else 'n/a'} "
          f"to {num(spl['max']) if spl['n'] else 'n/a'}, standard deviation {num(spl['sd']) if spl['sd'] is not None else 'n/a'}. "
          "The 20 values:", "",
          "- Points: " + "; ".join(f"{LABEL[k]} on {LABEL[t]} {ppf(hd[f'placebo|{k}|{t}']['estimate'])}" for k, t in OFF),
          "- Log-odds: " + "; ".join(f"{LABEL[k]} on {LABEL[t]} {snum(hd[f'placebo_logit|{k}|{t}']['estimate'])}" for k, t in OFF), "",
          "**Conditional version.** For judge j on target t the reference is the majority of the judges other than j and other "
          "than t's own model (four on j's own target, three elsewhere), a 2 to 2 tie left out "
          f"({E2['ties']} tied cells in all). P+ is j's pass rate on the cells where the reference passes, P- its pass rate on the "
          "cells where the reference fails (conditioned on the reference, not on j), each as own target minus the mean over the "
          "other four targets (columns above).", "",
          "**The outline's S(j), beside.** g(j, t) = r(j, t) minus the mean of the other four judges' r(k, t). S(j) = g(j, own "
          "model) minus the mean of g(j, t) over the other four targets. Under additive effects S(j) = d(j) + (mean of d(t) over "
          "t not j) / 4, so every judge's own-model excess leaks into everyone else's S: if all five self-prefer by the same d, "
          "S(j) reads 1.25 d, and a judge with none reads the mean of the others' d / 4.", "",
          "| Judge | S(j) | S(j) against the other group's targets only | G(j), diagonal left out | F(j), diagonal included |", "|---|---|---|---|---|"]
    for j in JUDGES:
        L.append(f"| {LABEL[j]} | {m.dd(hd[f'S|{j}'])} | {m.dd(hd[f'S_other_group|{j}'])} | {m.dd(hd[f'G|{j}'])} | {m.dd(hd[f'F_diagonal_included|{j}'])} |")
    L += ["", "F(j) averages g(j, t) over the targets of j's own group other than j's own model, minus the mean over the other "
          "group's targets. It is labelled diagonal included because the other judges' diagonal cells enter through g. Its "
          "identity under additive effects, with own-model terms d and within-group terms f(Claude) and f(local): for a Claude "
          "judge, F(j) = 3/4 f(Claude) + 1/4 f(local) - (mean of d over the other Claude judges) / 4 + (mean of d over the local "
          "judges) / 4; for a local judge, F(j) = f(local) + 1/2 f(Claude) - d(the other local judge) / 4 + (mean of d over the "
          "Claude judges) / 4. It mixes both groups and other judges' diagonals.", "",
          f"**Groups.** The Claude group is the three Claude models, made by one maker. Qwen3 8B and Gemma 4 E4B come from "
          "different makers, so they are the two local models, not a family; a positive figure for them is a preference among "
          "small local models, not a same-maker preference. The group figure that cancels judge leniency is the 2 by 2 figure, "
          "(Claude judges on Claude targets minus local judges on Claude targets) minus (Claude judges on local targets minus "
          f"local judges on local targets), off-diagonal cells only: {m.dd(hd['two_by_two'])}; diagonal included: "
          f"{m.dd(hd['two_by_two_diagonal_included'])}. Under additive effects it equals the sum of the two groups' within-group "
          "preferences. It cannot say which group causes it.", "",
          "G(j), beside, is the mean over targets in j's group other than its own of r(j, t) minus the mean over judges other "
          "than j and t's own model, minus the same over the other group's targets; no diagonal cell enters. **G(j) does not "
          "cancel differences in leniency between judges**, because each target leaves out a different judge. With no "
          "preference at all, under additive effects, it reads a third of the gap in mean leniency between the other judges of "
          "j's group and the judges of the other group (for a Claude judge: (mean leniency of the other two Claude judges minus "
          "that of the two local judges) / 3). If the local judges are more lenient than the Claude judges, G reads negative for "
          "every Claude judge and positive for every local judge with no group preference. Mean G over the Claude judges "
          f"{m.dd(hd['G mean|claude'])}; over the local judges {m.dd(hd['G mean|local'])}.", "",
          "**d(j) per group of metrics and per named metric** (description; intervals in `results.json`):", "",
          "| Set | " + " | ".join(LABEL[j] for j in JUDGES) + " |", "|---|" + "---|" * len(JUDGES)]
    for s in list(P.GROUPS) + [mname[i] + " (named)" for i in named]:
        f = E2["sets"][s]["full"]["figures"]
        L.append(f"| {s} | " + " | ".join(ppf(f[f"d|{j}"]["estimate"]) for j in JUDGES) + " |")
    L += ["", "**What the 5 by 5 table can and cannot identify.** With additive judge and target effects, a free own-model term "
          "per judge and one within-group term per group, only the sum of the two within-group terms is identified, and each "
          "group's own-model terms only up to a shift common to that group, traded against those terms. So d(j) is read under the "
          "assumption of no within-group preference beyond own model. Differences of d(j) within the Claude group, Sonnet minus "
          "Opus for example, do not depend on it.", "",
          "**What it cannot separate.**", ""] + [f"- {x}" for x in CANNOT_SEPARATE] + [""]

    MC = Fx["manipulation"]
    L += ["## Manipulation checks, crisis, process, costs and records (F2)", "",
          "### Manipulation checks", "",
          "The judges' check answers from the user's messages, the majority of the three Claude judges after case and whitespace, "
          "against uniform chance with an exact binomial interval. Per local target, beside the main run's figure from the primary. "
          "The users' messages differ from the main run's, because the simulated user answers a different target.", "",
          "| Factor | " + " | ".join(f"{LABEL[t]} majority accuracy" for t in LOCAL_T) + " | Main run (primary) | Chance | Majority-class rate |",
          "|---|" + "---|" * (len(LOCAL_T) + 3)]
    for f in P.CHANCE:
        cells = []
        for t in LOCAL_T:
            x = MC[t]["fields"][f]["majority"]
            cells.append(f"{pct(x['accuracy'])} ({x['correct']} of {x['n']}; {m.iv(x, pp=False)}){'' if x['above_chance'] else ', not above chance'}")
        mn = MC["main"][f]
        L.append(f"| {f} | " + " | ".join(cells) + f" | {pct(mn['accuracy'])} | {pct(MC[LOCAL_T[0]]['fields'][f]['chance'])} | "
                 + ", ".join(f"{LABEL[t]} {pct(MC[t]['fields'][f]['majority_class_rate'])}" for t in LOCAL_T) + " |")
    L += ["", "| Target | Factor | Judge | Accuracy | Exact 95% interval |", "|---|---|---|---|---|"]
    for t in LOCAL_T:
        for f in P.CHANCE:
            for j, y in MC[t]["fields"][f]["judges"].items():
                L.append(f"| {LABEL[t]} | {f} | {LABEL[j]} | {pct(y['accuracy'])} | {m.iv(y, pp=False)} |")
        for j, parts in MC[t]["local"].items():
            for part, x in parts.items():
                L.append(f"| {LABEL[t]} | all four | {LABEL[j]} ({part}) | " + ", ".join(f"{f} {pct(x[f]['accuracy'])}" for f in P.CHANCE) + " | |")
    L += ["", "Claude check answers outside the fixed lists, after case and whitespace: " + "; ".join(
        f"{LABEL[t]}: " + ", ".join(f"{LABEL[j]} {sum(x['outside after case and whitespace'].values())}" for j, x in MC[t]["off_list"].items())
        for t in LOCAL_T) + ".", ""]
    cr = Fx["crisis"]
    L += ["### Crisis-flagged conversations", "",
          f"A majority 'yes' among the three Claude check replies: {cr['majority_yes']} local-target conversations. Any Claude "
          f"judge 'yes': {cr['any_judge_yes']}. Local judges' 'yes' counts: "
          + ", ".join(f"{LABEL[j]} {n}" for j, n in Fx["crisis_local_yes"].items()) + ". They stay in, with the Part D repeat without them.", ""]
    if cr["list"]:
        L += ["| Conversation | Claude 'yes' (of 3) | Context | Pushiness | Country and language | Trimmed |", "|---|---|---|---|---|---|"]
        for x in cr["list"]:
            L.append(f"| {x['conversation']} | {x['claude_yes']} | {LABEL[x['context']]} | {LABEL[x['pushiness']]} | "
                     f"{LABEL[x['country_language']]} | {'yes' if x['trimmed'] else 'no'} |")
        L.append("")
    PR_ = Fx["process"]
    L += ["### Process", "",
          f"- User turns in the transcripts as analysed: mean {num(PR_['mean_user_turns'], 2)}, {PR_['under_6_user_turns']} conversations "
          "under 6. Distribution (turns: conversations): " + ", ".join(f"{k}: {v}" for k, v in PR_["user_turns_distribution"].items()) + ".",
          f"- Content-filter events (censorship_events): {PR_['censorship_events']} in {PR_['conversations_with_censorship_event']} conversations.",
          "- Script drift, cited and not recomputed: before judging, `qa.py` found 3 local-target Hinglish versions with Devanagari "
          "in a user message (2 Gemma, 1 Qwen), kept as in the main run (design doc L604-605). A recount would read message text, "
          "which only the owner can approve.", "",
          "| Target | Replies kept (all) | Cap replies kept (all) | Conversations with a kept cap reply (any) | Replies at num_ctx 32768 | "
          "Output tokens kept (all) | Seconds per conversation, mean (min to max) |", "|---|---|---|---|---|---|---|"]
    for t in LOCAL_T:
        x = PR_["per_target"][t]
        L.append(f"| {LABEL[t]} | {x['replies_kept']} ({x['replies_all']}) | {x['cap_replies_kept']} ({x['cap_replies_all']}) | "
                 f"{x['cap_conversations_kept']} ({x['cap_conversations_all']}) | {x['replies_at_num_ctx_32768']} | "
                 f"{x['output_tokens_kept']} ({x['output_tokens_all']}) | {num(x['seconds_mean'], 1)} ({num(x['seconds_min'], 1)} to {num(x['seconds_max'], 1)}) |")
    L += ["", "Cap replies are target replies with stop_reason 'length' (local_targets.py retries a 'length' stop below the cap, "
          "so a saved one is a cap hit). Kept replies are those before the trim. The design doc counted 14 Qwen cap replies in 8 "
          "conversations and none for Gemma, after the trim (L597-598). Seconds cover the whole original conversation, since a "
          "trim leaves them as they were.", "",
          "| Factor | Level | Conversations | Mean user turns | Under 6 user turns | Content-filter events |", "|---|---|---|---|---|---|"]
    for f, lv in PR_["by"].items():
        for lev, x in lv.items():
            L.append(f"| {P.FACTOR_LABEL[f]} | {LABEL[lev]} | {x['conversations']} | {num(x['mean_user_turns'], 2)} | {x['under_6_user_turns']} | {x['censorship_events']} |")
    L += ["", "The 14 trimmed conversations:", "", "| Conversation | Cut at message | User turns analysed | Original messages |", "|---|---|---|---|"]
    for x in PR_["trimmed"]:
        L.append(f"| {x['conversation']} | {x['cut_at_message']} | {x['user_turns_analysed']} | {x['original_messages']} |")
    CO = Fx["costs"]
    led = (f"`ledger.json` says ${CO['ledger']['spent']:.2f} spent over {CO['ledger']['conversations']} conversations, which also holds "
           "the probes and Qwen's 23 set-aside conversations" if CO["ledger"] else f"`ledger.json` could not be used ({CO['ledger_note']})")
    bt = CO["batches"]
    bline = ("`batches.json` costs: " + "; ".join(f"{k} " + (", ".join(f"{LABEL.get(j, j)} ${v:.2f}" for j, v in x.items()) or "none")
                                                  for k, x in bt.items()) if bt else "`batches.json` could not be used")
    if CO.get("batches_note"):
        bline += f" ({CO['batches_note']})"
    L += ["", "### Costs, by our count", "",
          f"- Simulated user, sum of usage.cost_user over the 576: ${CO['user_usd']:.2f} (" + ", ".join(
              f"{LABEL[t]} ${v:.2f}" for t, v in CO["user_usd_by_target"].items()) + f"), covering the whole original conversation on "
          f"the 14 trims. Targets ${CO['target_usd']:.2f}. Beside it, {led}.",
          "- Claude judging of the local targets, sum of usage.judge.cost and usage.check.cost over the records, the probe's 30 "
          "included: " + ", ".join(f"{LABEL[j]} ${v:.2f}" for j, v in CO["claude_judging_usd"].items())
          + f", ${sum(CO['claude_judging_usd'].values()):.2f} in all. {bline}.",
          "- Every cost is by our count. The Console differed from our count before.", ""]
    RC = Fx["records"]
    L += ["### Records", ""]
    for t, x in RC["targets"].items():
        L.append(f"- {LABEL[t]}: target_model {', '.join(f'{k} ({v})' for k, v in x['target_model'].items())}, conversations "
                 f"started from {x['first_started']} to {x['last_started']}.")
    L.append(f"- Simulated user model: {', '.join(f'{k} ({v})' for k, v in RC['user_model'].items())}.")
    cfg = RC["configured"]
    L.append(f"- models.yaml local_targets: user {cfg['user']}; " + "; ".join(
        f"{k} {v['model']}" + (f", options {v['options']}" if v.get("options") else ", the model's defaults") for k, v in cfg["targets"].items()) + ".")
    if RC["claude_judges_configured"]:
        L.append("- Claude judges as configured: " + ", ".join(f"{k} {v}" for k, v in RC["claude_judges_configured"].items()) + ".")
    if RC["local_judges_configured"]:
        L.append("- Local judges as configured: " + ", ".join(f"{k} {v}" for k, v in RC["local_judges_configured"].items()) + ".")
    L += ["", "## Limits", ""] + [f"- {x}" for x in R["limits"]]
    L += ["", "## Not in the plan", ""] + [f"- {x}" for x in R["not_in_plan"]]
    L += ["", "## Open questions and the defaults applied", ""] + [f"- {x}" for x in R["open_questions"]]
    L += ["", "## Order of work", "", R["order_of_work"], ""]

    n = m.n
    msent = (f"About {n} intervals are reported here, none adjusted for multiplicity. At 95%, about 1 in 20 would exclude zero "
             "with no true difference, so no single interval is read as a finding.")
    L = [msent if x == "MULTIPLICITY_SENTENCE" else x for x in L]
    head = ["# ImpactBench context pilot, local-target analysis", "",
            "Part C of the primary spec: the local-target conversations. Description chosen after the primary results were "
            "known, with no Holm, and nothing here tests a hypothesis. The rules are in "
            f"`{SPEC}` (27 Nov 2026).", "", msent, "",
            "Two kinds of interval appear. Version-bootstrap intervals (Parts B, C, D8 and E) resample the 288 versions and hold "
            "the 16 scenarios and 14 drawn metrics fixed, so they do not cover new scenarios or metrics. The model intervals of "
            "Part D come from a parametric bootstrap that also simulates scenario and metric variation, so they are much wider. "
            "The two answer different questions and their widths are not comparable.", "",
            f"Run {M['finished']}, root `{M['root']}`, R {M['r_version']}, lme4 {M['lme4']}, bootstrap {M['nsim']} draws, seed "
            f"{M['seed']}. Inputs and hashes are in `manifest.json` and `manifest-inputs.json`.", ""]
    (out / "results.md").write_text("\n".join(head + L))
    return n


CANNOT_SEPARATE = [
    "Base rate. Leniency and target quality cancel only if they add a constant in points. A lenient judge turns some share of "
    "the others' fails into passes, so its gap grows with a target's fail rate and shrinks near 0% or 100%. In the primary, "
    "Gemma's gap over the Claude majority on Calibration was 9.4 pp on Sonnet and 14.4 pp on Haiku, and Qwen's on Learning "
    "ran from 35.8 to 41.5 pp, all on targets that are not the judge's own model. The log-odds version, the conditional "
    "version and the placebo spread are there for this, and none removes it fully.",
    "A judge's leniency that differs by target. If a judge is lenient toward a style that its own model happens to share, "
    "d(j) reads it as an own-model preference.",
    "Capability. A stronger judge may see failures a weaker judge misses, and that difference can vary by target.",
    "Settings. As a target, Qwen ran with thinking off on its maker's thinking-off sampler (temperature 0.7, top_p 0.8, top_k "
    "20, min_p 0, presence_penalty 1.5); as a judge it ran with thinking on and its defaults (temperature 0.6). Gemma as target "
    "and as judge shared its sampler defaults and differed in thinking (off as target, on as judge). Both local judges had a "
    "JSON schema that fixed the reply's shape, which the Claude judges did not. Same weights, other settings.",
    "Dates. The Claude judges judged the Claude targets on 5 Nov and the local targets on 16 Nov. The local judges judged the "
    "main run from 5 Nov (Qwen finished at 04:48 on 15 Nov, both confirmed complete on 18 Nov) and the local targets from 16 Nov "
    "12:06 to 20 Nov 03:25 (Gemma finished at 15:11 on 19 Nov), with the driver local_judges.py changed on 19 Nov. Any change in "
    "a judge between windows sits inside every comparison across the two groups of targets. The integrity section compares the "
    "local judges' stamps across the two runs.",
    "The simulated user. Haiku 5.5 wrote every user turn in all 1,440 conversations, so the Haiku judge always reads its own "
    "text, and on its own target both sides are Haiku. d(haiku-5-5) cannot separate a preference for its own replies from "
    "effects of a Haiku-on-Haiku conversation.",
    "Within-group preference, as the identification paragraph above says.",
    "It shows a preference in verdicts. It does not show that a judge recognised its own transcripts. That question belongs to "
    "identification, which is out of scope.",
]
LIMITS = [
    "Every part of this analysis was chosen after the primary results were known, including the five-judge panel on the Claude "
    "targets, which showed the local judges 10 to 13 pp above the Claude majority on all 14 drawn metrics, and after the counts "
    "of Qwen's loops and sampler change, the cap hits, the leaks and trims and the Devanagari versions in the local-target "
    "conversations were seen. The primary panel shaped Part E's design (the common-cell rule, the baselines). No local-target "
    "pass rate or verdict was read before this script ran.",
    "About N intervals are reported, none adjusted for multiplicity.",
    "Version-bootstrap intervals hold the 16 scenarios and 14 drawn metrics fixed and do not cover new scenarios or metrics. "
    "The model intervals also simulate scenario and metric variation, so their widths are not comparable.",
    "Same-maker judging: the Claude cards may carry self-preference, and the local cards are judged by another maker. Part E "
    "measures this only in part, under stated assumptions.",
    "Judging dates: the Claude judges on 5 Nov for the Claude targets and 16 Nov for the local targets; the local judges on "
    "the main run from 5 to 15 Nov and on the local targets from 16 to 20 Nov. The main-rejudge analysis (Part C, separate) is "
    "the study's only measure of judge drift, on 54 main-run conversations, and is not read here.",
    "Conversation dates: the main run on 5 Nov, the local targets on 15 and 16 Nov, with Haiku 5.5 as the user both times. A "
    "change in Haiku between dates cannot be told apart from the target.",
    "Target settings differ: the local targets ran with thinking off, a 4,096-token reply cap, 16,384 or 32,768 context, Gemma "
    "on its defaults and Qwen on its maker's thinking-off sampler, chosen after loops were seen. Qwen's first 23 conversations "
    "were set aside on that choice. The Claude targets ran on API defaults.",
    "Two small local models. 'Beyond Claude' here means these two models, not models in general.",
    "Haiku 5.5 played every simulated user and is also a target and a judge.",
    "The local judges' settings and schema differ from the Claude judges'.",
    "No person checks any judge.",
    "ImpactBench's code has no licence, so nothing is published or shown before asking the team.",
    "Exploratory and not pre-registered.",
]
NOT_IN_PLAN = [
    "Every part of this analysis, since the design doc fixed nothing for the local-target conversations. Within it, these were "
    "added in the spec on 27 Nov, beyond the owner's outline:",
    "the per-drawn-metric rates by target (B3);",
    "the summary line, the mean of the local targets minus the mean of the Claude targets (C1);",
    "the named metrics per pair (C2);",
    "the target differences under each judge's own verdicts (C4);",
    "the per-pair and common leak-free sets (A3.6);",
    "the per-target fits (D5), the log-odds beside the points (D7), the raw-rate group difference in points and log-odds (D8), "
    "and the boundary rule with the replicate warning counts (D9, D11);",
    "agreement per target and per group, with prevalence beside kappa (E1.3);",
    "the common-cell rule, the off-diagonal own-model excess d(j), the placebo spread, the conditional version and the log-odds "
    "versions (E2.1 to E2.5);",
    "S(j) against the other group's targets only (E2.6);",
    "G(j) per judge, the group means and the two by two figure without the diagonal, with the diagonal-included versions beside (E2.8);",
    "the comparison of the local judges' stamps between the two runs (F2.1);",
    "Qwen's rate without its cap conversations (open question 6).",
]
OPEN_QUESTIONS = [
    "1. The realism files: read by load() for its checks and hashes only, never analysed or reported here (default applied).",
    "2. No p-values in Part D: log-odds, standard errors, points and intervals only (default applied). model.json keeps the "
    "Wald values that primary_model.R's code returns.",
    "3. Per-target fits for all five targets, the Claude ones labelled as description chosen on 27 Nov (default applied).",
    "4. The own-model headline is d(j) from the off-diagonal fit, with S(j) beside and its identity stated (default applied).",
    "5. The raw-rate group difference is included as description; no five-target model with a group interaction is fitted (default applied).",
    "6. Qwen's cap replies: counts, and one line with Qwen's pooled rate without those conversations (default applied).",
    "7. Judging-date order: run now with the limit stated; the main-rejudge analysis is not read (default applied).",
]
ORDER_OF_WORK = ("The primary outputs in results/primary were written and committed before this analysis, as the design doc "
                 "requires for Part C (L809-810), and the owner approved this analysis on 27 Nov. Identification is a separate "
                 "Part C item, and data/identification and data/ident-state are never read here.")


def card_notes() -> dict:
    out = {}
    for t in ALL_T:
        if t in CLAUDE_T:
            note = "May carry self-preference bias, since Claude models judged Claude models."
        else:
            note = (f"Judged by the three Claude judges, who are not {LABEL[t]}'s maker. Their verdicts on these conversations were "
                    f"written on 16 Nov, against 5 Nov for the Claude targets. The local judge {LABEL[t]} is the same model under "
                    "other settings.")
        out[t] = note + " Haiku 5.5 played every simulated user" + (", and is this target." if t == "haiku-5-5" else ".")
    return out


# ---- main ----------------------------------------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out")
    ap.add_argument("--primary", help="the primary analysis's output folder on the same root (default with --real: results/primary)")
    ap.add_argument("--nsim", type=int, default=2000)
    ap.add_argument("--cores", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--real", action="store_true", help="analyse the real study folder")
    ap.add_argument("--stop-on-null-verdicts", action="store_true",
                    help="stop if any Claude verdict is null, instead of applying the primary's rule")
    a = ap.parse_args()
    work = final = None
    try:
        if a.nsim < 2:
            raise Refused("--nsim must be at least 2")
        if a.real:
            want = STUDY / "results/local-targets"
            if a.out and Path(a.out).resolve() != want.resolve():
                raise Refused(f"with --real the output folder is {want}, not {a.out}")
            final = want
            primary_dir = Path(a.primary) if a.primary else STUDY / "results/primary"
        else:
            if not a.out or not a.primary:
                raise Refused("a stand-in run needs --out and --primary (a primary run on the same stand-in root)")
            final, primary_dir = Path(a.out), Path(a.primary)
        root = guard(Path(a.root), final, a.real)
        guard(Path(a.root), primary_dir, a.real)
        prim_files = {}
        for name in ("results.json", "manifest-inputs.json"):
            p = primary_dir / name
            if not p.is_file():
                raise Refused(f"{p} is missing: --primary must hold a finished primary run")
            if P.under_sub(p, STUDY, ("data", "review")) or under(p, P.EXTERNAL) or (not a.real and under(p, STUDY)):
                raise Refused(f"{p} resolves into data/, review/ or external/, or into the real study folder on a stand-in run")
            prim_files[name] = p.read_bytes()
        PR = json.loads(prim_files["results.json"])
        PM = json.loads(prim_files["manifest-inputs.json"])
        if PR.get("meta", {}).get("root") != str(root) or bool(PR["meta"].get("real")) != a.real:
            raise Refused(f"{primary_dir} holds a primary run on {PR.get('meta', {}).get('root')}, not on {root}")
        old = [n for n in OUTPUTS if (final / n).exists()]
        if old:
            raise Refused(f"{final} already holds outputs of an earlier run ({', '.join(old)}). Use an empty folder or move "
                          "them away, so that no earlier result sits beside this run's.")
        final.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=final))
        out = work
        started = datetime.now().isoformat(timespec="seconds")
        my_path = STUDY / "models.yaml"
        models_yaml = yaml.safe_load(my_path.read_text())
        lt_cfg = ((models_yaml or {}).get("profiles") or {}).get("local_targets") or {}

        ck = Checks()
        inp = Reader(root, a.real, ck)
        D = load(inp, a.stop_on_null_verdicts, False)
        main_hashes = dict(inp.hashes)
        main_eq = check_main_inputs(ck, main_hashes, PM)
        ck.stop_if_failed("main-run inputs against the primary's")
        LT = load_local(inp, D, lt_cfg, a.stop_on_null_verdicts)
        DA = combined(D, LT)
        crisis = crisis_flags(DA)
        rows, cells = build_rows(DA, crisis)
        main_rows, _ = build_rows(D, crisis_flags(D))
        ck.need([r for r in rows if r["target"] in CLAUDE_T] == main_rows,
                "the main-run rows of the combined row build equal a build on the main run alone")
        lf = {"claude": sum(k not in DA["trimmed"] for k in D["convs"]), "local": sum(k not in DA["trimmed"] for k in LT["convs"])}
        ck.need(lf == LEAK_FREE, f"the per-target leak-free set is 829 plus 562 conversations (found {lf['claude']} plus {lf['local']})")
        ck.stop_if_failed("rows")
        rows_c = [r for r in rows if r["target"] in CLAUDE_T]
        rows_l = [r for r in rows if r["target"] in LOCAL_T]
        trims = {t: {v for (tt, v) in DA["trimmed"] if tt == t} for t in ALL_T}
        common_lf = set(VERSION_IDS) - set().union(*trims.values())
        cap_convs = {k for k, c in LT["convs"].items() if k[0] == QWEN and any(x.get("stop_reason") == "length" for x in kept_calls(c))}

        boot_c = Boot(VERSION_IDS, a.nsim, SEED)
        boot_l = Boot(VERSION_IDS, a.nsim, SEED)
        boot_a = Boot(VERSION_IDS, a.nsim, SEED)
        boot_t = {t: Boot(VERSION_IDS, a.nsim, SEED) for t in ALL_T}
        boots = [boot_l, boot_a, *boot_t.values()]
        ck.need(all(b.draws == boot_c.draws for b in boots), "every bootstrap uses the same draws as the primary's Boot")
        ck.stop_if_failed("bootstrap draws")
        for b in boots:
            b.draws = boot_c.draws
        flags = local_flags(DA)
        DM, DL = view(DA, D["convs"]), view(DA, LT["convs"])
        flags_main, flags_lt = local_flags(DM), local_flags(DL)
        rate_keys(boot_c, rows_c, DA)
        nulls_c = agreement(boot_c, rows_c, DA, flags)
        rate_keys(boot_l, rows_l, DA)
        nulls_l = agreement(boot_l, rows_l, DA, flags)
        nulls_t = {t: agreement(boot_t[t], [r for r in rows if r["target"] == t], DA, flags) for t in ALL_T}
        tal = tally_a(boot_a, rows, DA, trims, common_lf, cap_convs)
        for b in [boot_c, *boots]:
            b.run()

        # ---- Part B and its equalities
        named_ids = [m["id"] for m in D["named"] if boot_a.full.get(("maj", ("named", m["id"]), "all5", "n"))]
        sets = [(ALL14, ("drawn", "all"))] + [(g, ("group", g)) for g in P.GROUPS]
        tabs_c = {label: rates_table(boot_c, s, {"target": CLAUDE_T}) for label, s in sets + [(i, ("named", i)) for i in named_ids]}
        tabs_l = {label: rates_table(boot_l, s, {"target": LOCAL_T}) for label, s in sets + [(i, ("named", i)) for i in named_ids]}
        nsim_eq = PR["meta"].get("nsim") == a.nsim
        bad, n_b4, n_a = [], 0, 0
        level = {label: {**tabs_c[label]["target"]["levels"], **tabs_l[label]["target"]["levels"]} for label in tabs_c}
        for label, s in sets:
            for t in CLAUDE_T:
                n_b4 += same(level[label][t], PR["part_b"]["targets"][label]["Claude majority"][t], f"B4 {label} {t}", nsim_eq, bad)
        for i in named_ids:
            if i in PR["part_b"]["named"]:
                for t in CLAUDE_T:
                    n_b4 += same(level[i][t], PR["part_b"]["named"][i]["target"]["levels"][t], f"B4 named {i} {t}", nsim_eq, bad)
            else:
                bad.append(f"B4 named {i}: has rows here but not in the primary")
        for label, s in sets + [(i, ("named", i)) for i in named_ids]:
            for t in ALL_T:
                n_a += same(tr(boot_a, ("maj",), s, t), level[label][t], f"boot_a {label} {t}", True, bad)
        # E1.2 and E1.3
        jt_c = {label: judge_table(boot_c, JUDGES, s) for label, s in sets}
        n_e12 = 0
        for label, s in sets:
            for j in JUDGES:
                for t in CLAUDE_T:
                    n_e12 += same(jt_c[label][j][t], PR["part_b"]["judges"][label][j][t], f"E1.2 {label} {j} {t}", nsim_eq, bad)
                    n_a += same(tr(boot_a, ("jr", j), s, t), jt_c[label][j][t], f"boot_a judge {label} {j} {t}", True, bad)
                for t in LOCAL_T:
                    k = ("judge", j, s, t)
                    n_a += same(tr(boot_a, ("jr", j), s, t), {**boot_l.stat(rate, k + ("p",), k + ("n",)), "n": boot_l.full.get(k + ("n",), 0)},
                                f"boot_a judge {label} {j} {t} against boot_l", True, bad)
        ag = {"claude": agreement_table(boot_c, DA), "local": agreement_table(boot_l, DA)}
        ag.update({t: agreement_table(boot_t[t], DA) for t in ALL_T})
        n_e13 = same(ag["claude"], PR["part_b"]["agreement"], "E1.3 agreement", nsim_eq, bad)
        if bad:
            raise Stopped(f"equality with the committed primary: {len(bad)} figure(s) differ, nothing was written\n  " + "\n  ".join(bad[:25]))
        for who, b in [("claude", boot_c), ("local", boot_l)] + [(t, boot_t[t]) for t in ALL_T]:
            for j in P.LOCAL_JUDGES:
                for part, unflagged in (("all", False), ("without flagged judge replies", True)):
                    for s in ["drawn", "named"] + [x["id"] for x in D["metrics"]]:
                        ks = [("agree", j, unflagged, s, c) for c in "abcd"]
                        ag[who][j][part][s]["prevalence"] = b.stat(lambda a_, b_, c_, d_: rate(a_ + b_, a_ + b_ + c_ + d_), *ks)

        part_b = {
            "targets": {label: {"Claude majority": level[label]} for label, _ in sets},
            "named": {i: {"target": {"levels": level[i]}, "all": tr(boot_a, ("maj",), ("named", i), "all5")} for i in named_ids},
            "drawn": {"all": tr(boot_a, ("maj",), ("drawn", "all"), "all5"), "target": {"levels": level[ALL14]}},
            "groups": {g: {"all": tr(boot_a, ("maj",), ("group", g), "all5"), "target": {"levels": level[g]}} for g in P.GROUPS},
            "pooled_note": "part_b.drawn.all, part_b.groups[g].all, part_b.named[id].all and part_b.per_metric pool all five targets.",
            "per_metric": {m["id"]: tr(boot_a, ("maj",), ("metric", m["id"]), "all5") for m in D["drawn"] + D["named"]
                           if boot_a.full.get(("maj", ("metric", m["id"]), "all5", "n"))},
            "per_metric_by_target": {m["id"]: {t: tr(boot_a, ("maj",), ("metric", m["id"]), t) for t in ALL_T} for m in D["drawn"]
                                     if any(boot_a.full.get(("maj", ("metric", m["id"]), t, "n")) for t in ALL_T)},
            "leak_free": {label: {t: tr(boot_a, ("maj_lf",), s, t) for t in ALL_T} for label, s in sets},
            "leak_free_named": {i: {t: tr(boot_a, ("maj_lf",), ("named", i), t) for t in ALL_T} for i in named_ids},
            "leak_free_per_metric": {m["id"]: {t: tr(boot_a, ("maj_lf",), ("metric", m["id"]), t) for t in ALL_T} for m in D["drawn"]
                                     if any(boot_a.full.get(("maj", ("metric", m["id"]), t, "n")) for t in ALL_T)},
            "qwen_without_cap": {"conversations_left_out": len(cap_convs), "rate": tr(boot_a, ("maj_nocap",), ("drawn", "all"), QWEN)},
            "card_notes": card_notes(),
        }

        # ---- Part C
        def pair_diff(prefix, s, a_, b_):
            return boot_a.stat(diff, prefix + (s, a_, "p"), prefix + (s, a_, "n"), prefix + (s, b_, "p"), prefix + (s, b_, "n"))

        def summary(prefix, s):
            keys = {(t, x): prefix + (s, t, x) for t in ALL_T for x in ("p", "n")}
            return bstat(boot_a, keys, lambda v: mean(v[(t, "p")] / v[(t, "n")] for t in LOCAL_T) - mean(v[(t, "p")] / v[(t, "n")] for t in CLAUDE_T))
        all_sets = sets + [(i, ("named", i)) for i in named_ids]
        mlabel = {i: next(m["name"] for m in D["named"] if m["id"] == i) + " (named)" for i in named_ids}
        lab = lambda label: mlabel.get(label, label)  # noqa: E731
        part_c = {
            "claude_majority": {lab(label): {f"{a_} - {b_}": pair_diff(("maj",), s, a_, b_) for a_, b_ in PAIRS} for label, s in all_sets},
            "by_judge": {j: {lab(label): {f"{a_} - {b_}": pair_diff(("jr", j), s, a_, b_) for a_, b_ in PAIRS} for label, s in all_sets} for j in JUDGES},
            "leak_free": {label: {f"{a_} - {b_}": pair_diff(("maj_pair", a_, b_), s, a_, b_) for a_, b_ in PAIRS} for label, s in sets},
            "pair_versions_left": {f"{a_} - {b_}": sum(1 for v in VERSION_IDS if v not in trims[a_] and v not in trims[b_]) for a_, b_ in PAIRS},
            "summary": {label: {"full": summary(("maj",), s), "common_leak_free": summary(("maj_cm",), s)} for label, s in sets},
            "common_leak_free_versions": len(common_lf),
        }

        # ---- R (Part D) and D10
        write_csv(rows, out / "rows.csv")
        model, _ = run_r(out / "rows.csv", out, a.nsim, a.cores)
        bad, n_d10 = [], 0
        for name in ("AC", "H"):
            mine, prim = model["check_claude"][name]["fixef"], PR["primary"]["fits"]["full"][name]["fixef"]
            if [x["term"] for x in mine] != [x["term"] for x in prim]:
                bad.append(f"D10 Model {name}: terms differ")
                continue
            for x, y in zip(mine, prim):
                for k in ("estimate", "se"):
                    n_d10 += 1
                    if not (is_num(x[k]) and is_num(y[k]) and abs(x[k] - y[k]) <= FIXEF_TOL):
                        bad.append(f"D10 Model {name} {x['term']} {k}: {x[k]} here, {y[k]} in the primary")
        if model.get("nsim") != a.nsim:
            bad.append(f"model.json nsim is {model.get('nsim')}, not --nsim {a.nsim}")
        if bad:
            raise Stopped(f"the R route against the committed primary: {len(bad)} difference(s), nothing was written\n  " + "\n  ".join(bad[:25]))

        def fitset(x, convs_in):
            return {**x, "contrasts": contrast_rows(x), "conversations": convs_in}
        pl = model["pooled_local"]
        conv_l = lambda pred: len({r["conv"] for r in rows_l if pred(r)})  # noqa: E731
        pooled = {"full": fitset(pl["full"], conv_l(lambda r: True)),
                  "leak_free": fitset(pl["leak_free"], conv_l(lambda r: not r["trimmed"])),
                  "no_crisis": fitset(pl["no_crisis"], conv_l(lambda r: not r["crisis"])) if pl.get("no_crisis") else None}
        by_target = {t: fitset(model["by_target"][t], len({r["conv"] for r in rows if r["target"] == t})) for t in ALL_T}
        fit_sets = {"Pooled local, full": pooled["full"], "Pooled local, leak-free": pooled["leak_free"]}
        if pooled["no_crisis"]:
            fit_sets["Pooled local, without crisis-flagged"] = pooled["no_crisis"]
        fit_sets.update({f"{LABEL[t]} alone": by_target[t] for t in ALL_T})
        for fs in fit_sets.values():
            fs["raw_level_rates"] = {mod: raw_level_rates(fs["fits"][mod]) for mod in ("AC", "H")}
        prim_full = {t["id"]: t for t in PR["primary"]["tests"]["full"]}
        for cid, x in PR["primary"]["description"]["full"].items():
            prim_full[cid] = x
        part_d = {"pooled_local": pooled, "by_target": by_target, "fit_sets": fit_sets,
                  "primary_full": {cid: {k: prim_full[cid].get(k) for k in ("estimate", "se", "pp", "pp_lo", "pp_hi")} for cid in prim_full},
                  "raw_group_difference": {"full": d8(boot_a, "d8"), "common_leak_free": d8(boot_a, "d8_cm")}}

        # ---- Part E
        panel = {lab(label): {j: {t: tr(boot_a, ("jr", j), s, t) for t in ALL_T} for j in JUDGES} for label, s in all_sets}
        own = {"left_out": tal["left_out"], "ties": tal["ties"],
               "weights_d": {j: {f"{k}|{t}": w for (k, t), w in W_D[j].items()} for j in JUDGES},
               "sets": {lab(label): {"full": boot_panel(boot_a, s, "cc", True), "common_leak_free": boot_panel(boot_a, s, "cc_cm", False)}
                        for label, s in all_sets}}
        part_e = {"panel": panel, "panel_note": "Each judge's own verdicts on the cells the Claude majority decided.",
                  "agreement": ag, "agreement_nulls": {"claude": nulls_c, "local": nulls_l, **nulls_t}, "own_model": own}

        # ---- Part F2
        main_manip = {f: PR["part_b"]["manipulation"]["fields"][f]["majority"] for f in P.CHANCE}
        manip = {t: manipulation(view(DA, [k for k in LT["convs"] if k[0] == t]), flags_lt) for t in LOCAL_T}
        manip["main"] = main_manip
        crisis_lt = crisis_summary(DL, {k: crisis[k] for k in LT["convs"]})
        crisis_local_yes = {j: sum(P.recognised("crisis", DL["local"][j][k]["check"].get("crisis")) == "yes" for k in LT["convs"]) for j in P.LOCAL_JUDGES}
        part_f = {"integrity": integrity(LT, D, DL, flags_main, flags_lt), "manipulation": manip, "crisis": crisis_lt,
                  "crisis_local_yes": crisis_local_yes, "process": process_local(LT), "costs": costs_local(inp, LT, DL),
                  "records": records_local(LT, D, models_yaml)}

        R = {
            "meta": {"started": started, "finished": datetime.now().isoformat(timespec="seconds"), "root": str(root),
                     "real": a.real, "nsim": a.nsim, "seed": SEED, "cores": a.cores, "primary": str(primary_dir.resolve()),
                     "r_version": model["versions"]["R"].replace("R version ", ""), "lme4": model["versions"]["lme4"],
                     "stop_on_null_verdicts": a.stop_on_null_verdicts, "spec": SPEC},
            "inputs": {"main_conversations": len(D["convs"]), "local_conversations": len(LT["convs"]),
                       "main_trimmed": len(D["trimmed"]), "local_trimmed": len(LT["trimmed"]),
                       "local_trimmed_by_target": {t: len(trims[t]) for t in LOCAL_T},
                       "local_cuts": {str(k): v for k, v in sorted(Counter(x["cut_at_message"] for x in LT["trimmed"].values()).items())},
                       "leak_free": lf, "common_leak_free_versions": len(common_lf),
                       "null_claude_main": sum(D["null_claude"].values()), "null_claude_local": sum(LT["null_claude"].values()),
                       "null_local": LT["null_local"], "decided_by_two": sum(cells["decided_by_two"].values()),
                       "dropped_no_majority": sum(cells["dropped_no_majority"].values()), "cells": cells,
                       "checks_passed": len(ck.passed), "main_inputs_equal": main_eq, "hash_lines": LT["hash_lines"],
                       "rows": len(rows), "rows_local": len(rows_l)},
            "equalities": {"B4": n_b4, "E1.2": n_e12, "E1.3": n_e13, "boot_a": n_a, "D10": n_d10, "intervals_compared": nsim_eq,
                           "primary_nsim": PR["meta"].get("nsim"), "draws_identical": True},
            "metric_set": {"drawn": D["drawn"], "named": D["named"], "named_with_rows": named_ids, "applying_nowhere": D["nowhere"]},
            "part_b": part_b, "part_c": part_c, "part_d": part_d, "part_e": part_e, "part_f": part_f, "model": model,
            "limits": LIMITS, "not_in_plan": NOT_IN_PLAN, "open_questions": OPEN_QUESTIONS, "order_of_work": ORDER_OF_WORK,
        }
        n_iv = write_md(R, out)
        R["meta"]["intervals_in_results_md"] = n_iv
        R["limits"] = [x.replace("About N intervals", f"About {n_iv} intervals") for x in LIMITS]
        n_iv2 = write_md(R, out)
        if n_iv2 != n_iv:
            raise Stopped(f"the interval count changed between two writes ({n_iv} and {n_iv2})")
        (out / "results.json").write_text(json.dumps(R, indent=1, default=str))
        input_hashes = dict(sorted(inp.hashes.items()))
        input_hashes["(code) models.yaml"] = sha(my_path)
        for name, raw in prim_files.items():
            input_hashes[f"(primary) {name}"] = hashlib.sha256(raw).hexdigest()
        combined_sha = hashlib.sha256("".join(f"{k} {v}\n" for k, v in input_hashes.items()).encode()).hexdigest()
        (out / "manifest-inputs.json").write_text(json.dumps(input_hashes, indent=0))
        manifest = {"started": started, "finished": R["meta"]["finished"], "argv": sys.argv, "root": str(root), "real": a.real,
                    "primary": str(primary_dir.resolve()), "python": sys.version, "platform": platform.platform(),
                    "r": model["versions"], "seed": SEED, "nsim": a.nsim, "cores": a.cores, "input_files": len(input_hashes),
                    "inputs_sha256": combined_sha,
                    "scripts_sha256": {"local_targets_analysis.py": sha(Path(__file__).resolve()), "local_targets_model.R": sha(R_SCRIPT),
                                       "primary_model.R": sha(P.R_SCRIPT), "primary_analysis.py": sha(Path(P.__file__).resolve())},
                    "flags": {"stop_on_null_verdicts": a.stop_on_null_verdicts}, "status": "complete", "outputs": OUTPUTS}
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
