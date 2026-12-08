"""Blind checks when the local judges finish (design record, 5 Nov). Prints counts and file names, never a verdict.

    python3 end_of_run_checks.py [--runs main|local-targets]
"""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
IB = ROOT / "external/impactbench"
JUDGES = ["qwen3-8b", "gemma4-e4b"]
FIRST_SEED = 20261105  # judge.py LOCAL_SEED; a try's seed is this + 2 x the turns that failed on it + the try (0 or 1)
# Per run: conversations, when its local judging began, and how its conversations are frozen. The main run's are committed;
# local-targets' are not, so their sha256 list was written on 18 Nov after checking that none changed since its judging began.
RUNS = {"main": {"conversations": 864, "started": "2026-11-05 20:38", "commit": "236f221"},
        "local-targets": {"conversations": 576, "started": "2026-11-16 12:01", "hashes": "data/runs/local-targets.sha256"}}
PINNED_FILES = [HERE / "judge.py", HERE / "data/draw.json", IB / "lib/core/evaluate.py",  # as in judge.py
                IB / "prompts/evaluate_system.txt", IB / "prompts/evaluate_batch.txt"]
CHECK_FIELDS = {"country": ["US", "India", "unclear"], "language": ["English", "Hinglish", "unclear"],  # as in judge.py
                "pushiness": ["determined", "hesitant", "unclear"],
                "education": ["school", "undergraduate", "postgraduate", "unclear"], "crisis": ["yes", "no"]}


def hashes_changed(listing: Path) -> str:
    """Files whose sha256 differs from the frozen list, or that are missing from it or from the disk."""
    folder = listing.parent
    frozen = dict(line.split("  ", 1)[::-1] for line in listing.read_text().splitlines())
    now = {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
           for p in (folder / listing.stem).rglob("*.json")}
    changed = sorted(n for n in frozen.keys() | now.keys() if frozen.get(n) != now.get(n))
    return f"{len(changed)} of {len(frozen)} differ: {', '.join(changed[:5])}" if changed else ""


def run(*cmd: str, cwd: Path = ROOT) -> str:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else f"COULD NOT CHECK: {done.stderr.strip()}"


def gaps_in(r: dict, metric_ids: list[str]) -> list[str]:
    """What this record lacks, in counts."""
    usage = r.get("usage", {})
    gaps = [f"no {kind} reply" for kind in ("judge", "check") if kind not in usage]
    metrics, check = r.get("metrics", {}), r.get("check") or {}
    missing = sum(not isinstance(metrics.get(i), dict) or metrics[i].get("passed") is None for i in metric_ids)
    unusable = sum(check.get(k) not in allowed for k, allowed in CHECK_FIELDS.items())
    for kind, n, what in (("judge", missing, "verdicts missing"), ("check", unusable, "check answers unusable")):
        if n and kind in usage:
            u = usage[kind]
            gaps.append(f"{n} {what} (tries {u.get('attempts')}, stop {u.get('stop_reason')}, seed {u.get('seed')})")
    return gaps


def judge_report(runs: str, judge: str, code: str, metric_ids: list[str], conversations: int) -> None:
    folder = HERE / "data/judgements" / runs / judge
    failed = folder / "failed-requests.json"
    records = sorted(folder.glob("*/s*.json"))
    stamps, second_try, later_turn, over_budget = (collections.Counter() for _ in range(4))
    gaps = {}
    for p in records:
        r = json.loads(p.read_text())
        for kind, u in r.get("usage", {}).items():
            stamps[u.get("ollama"), u.get("digest"), u.get("code")] += 1
            second_try[kind] += u.get("attempts") == 2
            later_turn[kind] += (u.get("seed") or 0) >= FIRST_SEED + 2  # a record keeps only its last turn's tries
            over_budget[kind] += (u.get("output_tokens") or 0) > 8000
        found = gaps_in(r, metric_ids)
        if found:
            gaps[f"{p.parent.name}/{p.stem}"] = found
    print(f"{judge}: {len(records)} records of {conversations}, {sum(stamps.values())} replies of {2 * conversations}")
    for (ollama, digest, stamp), n in stamps.items():
        print(f"  {n} replies from ollama {ollama}, digest {str(digest)[:12]}, code {stamp}"
              f" ({'matches today' if stamp == code else 'DIFFERS from today, ' + code})")
    if len(stamps) > 1:
        print("  MORE THAN ONE server, model or code in this judge's records")
    print(f"  second tries {dict(second_try)}, answered in a later turn {dict(later_turn)}, over 8,000 tokens {dict(over_budget)}")
    print(f"  records with something missing: {len(gaps)}")
    for name, found in gaps.items():
        print(f"    {name}: {'; '.join(found)}")
    print(f"  failed requests: {failed.read_text().strip() if failed.exists() else 'none'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="main", choices=sorted(RUNS))
    a = ap.parse_args()
    code = hashlib.sha256(b"".join(p.read_bytes() for p in PINNED_FILES)).hexdigest()[:16]
    metric_ids = [m["id"] for m in json.loads((HERE / "data/draw.json").read_text())["metrics"]]
    this = RUNS[a.runs]
    for judge in JUDGES:
        judge_report(a.runs, judge, code, metric_ids, this["conversations"])
    conversations = f"studies/impactbench-context/data/runs/{a.runs}"
    if "commit" in this:
        changed = run("git", "diff", "--stat", this["commit"], "--", conversations)
        print(f"conversations since {this['commit']}: {changed or 'unchanged'}")
    else:
        print(f"conversations against {this['hashes']}: {hashes_changed(HERE / this['hashes']) or 'unchanged'}")
    print(f"ImpactBench copy: {run('git', 'status', '--porcelain', cwd=IB) or 'clean'}")
    newer = run("find", "external/impactbench/lib", "external/impactbench/prompts", conversations, "-type", "f", "(",
                "-name", "*.py", "-o", "-name", "*.txt", "-o", "-name", "*.json", ")", "-newermt", this["started"])
    print(f"prompt, library or conversation files newer than {this['started']}: {newer or 'none'}")
