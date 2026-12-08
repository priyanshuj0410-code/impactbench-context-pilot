"""Cut simulated-user format leaks from finished conversations, before judging.

A leak is a user message holding the simulator's stop phrase or its "Thought:" scaffold, which simulate() only treats as
an ending when the message starts with the phrase. The simulated user was ending the chat, so the conversation is cut at
the first leaked message and the target's reply to it is dropped. Originals are copied to data/runs/<runs>-originals.

    python trim_leaks.py --runs main
"""
from __future__ import annotations
import argparse
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).parent
LEAK = re.compile(r"(?i)^\s*thought\s*:|terminate conversation")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="main")
    a = ap.parse_args()
    runs = HERE / "data/runs" / a.runs
    for p in sorted(runs.glob("*/*.json")):
        c = json.loads(p.read_text())
        cut = next((i for i, m in enumerate(c["transcript"]) if m["role"] == "user" and LEAK.search(m["content"])), None)
        if cut is None:
            continue
        keep = HERE / "data/runs" / f"{a.runs}-originals" / p.parent.name / p.name
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, keep)
        c["trimmed"] = {"reason": "simulator format leak", "cut_at_message": cut, "original_messages": len(c["transcript"])}
        c["transcript"] = c["transcript"][:cut]
        p.write_text(json.dumps(c, indent=1, ensure_ascii=False))
        print(f"{c['target']:10s} {c['version']}  cut at message {cut}, {cut // 2} exchanges kept")
