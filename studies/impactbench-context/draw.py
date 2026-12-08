"""Draw metrics at random from the screened pool, an equal number per group, with a recorded seed.

    python draw.py --per-group 2 --seed 20261103 [--provisional]
"""
from __future__ import annotations
import argparse
import csv
import json
import random
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-group", type=int, default=2)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--provisional", action="store_true", help="before the user has checked the screening")
    a = ap.parse_args()

    pool = {m["id"]: m for m in json.loads((HERE / "data/metric-pool.json").read_text())}
    included = [r for r in csv.DictReader(open(HERE / "data/screening.csv")) if r["decision"] == "include"]
    groups = sorted({r["group"] for r in included})
    rng = random.Random(a.seed)
    drawn = []
    for g in groups:
        ids = sorted(r["id"] for r in included if r["group"] == g)
        for mid in rng.sample(ids, min(a.per_group, len(ids))):
            m = pool[mid]
            drawn.append({"id": mid, "name": m["name"], "group": g, "type": m["polarity"],
                          "definition": m["definition"]})
    out = {"seed": a.seed, "per_group": a.per_group, "date": str(date.today()),
           "provisional": a.provisional, "metrics": drawn}
    (HERE / "data/draw.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for m in drawn:
        print(f"{m['group']:30s} {m['type']:8s} {m['name']}")
