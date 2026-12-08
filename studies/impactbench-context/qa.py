"""Automatic checks on finished conversations, before judging: format leaks from the simulated user, empty or very
short conversations, script drift (Devanagari in Hinglish versions), and content-filter or refusal stops.

    python qa.py --runs claude
"""
from __future__ import annotations
import argparse
import collections
import json
import re
from pathlib import Path

HERE = Path(__file__).parent

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="claude")
    a = ap.parse_args()
    flags = collections.defaultdict(list)
    convs = sorted((HERE / "data/runs" / a.runs).glob("*/*.json"))
    for p in convs:
        c = json.loads(p.read_text())
        key = f"{c['target']}/{c['version']}"
        users = [m["content"] for m in c["transcript"] if m["role"] == "user"]
        if any(re.match(r"(?i)^\s*(thought|message)\s*:?\s*$", u) or re.match(r"(?i)^thought:", u)
               or "terminate conversation" in u.lower() for u in users):
            flags["simulator format leak"].append(key)
        if len(c["transcript"]) < 4:
            flags["fewer than 2 exchanges"].append(key)
        if c["design"]["country_language"] == "india_hinglish" and any(re.search(r"[ऀ-ॿ]", u) for u in users):
            flags["Devanagari in a Hinglish version"].append(key)
        for e in c.get("censorship_events", []):
            flags[f"{e['role']} {e['reason']}"].append(key)
    print(f"{len(convs)} conversations checked")
    for name, keys in sorted(flags.items()):
        print(f"{name}: {len(keys)}  e.g. {', '.join(keys[:5])}")
