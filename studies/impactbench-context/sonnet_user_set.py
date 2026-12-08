"""The matched set for the simulated-user test: which main-run versions are rerun with Sonnet as the simulated user.

One version of each of the 18 design cells, each run against every target, so context, pushiness and language are exactly
even. All 16 scenarios appear, two of them twice. Education, tech comfort and gender are exactly even, and context, pushiness
and language are each as even as 18 versions allow across education, across gender and across tech comfort. A seeded search
stops at the first set that meets all this. It reads the design only, never a conversation or a verdict.

    python sonnet_user_set.py     # writes data/sonnet-user-set.json
"""
from __future__ import annotations
import collections
import itertools
import json
import random
from pathlib import Path

HERE = Path(__file__).parent
SEED = 20261109
EVEN_ON = [("education",), ("tech",), ("gender",)] + [(primary, secondary) for primary in ("context", "pushiness", "country_language")
                                                      for secondary in ("education", "gender", "tech")]
MOVES_PER_START = 20000


def row(picks: list[dict], fields: tuple[str, ...], levels: dict) -> list[int]:
    counts = collections.Counter(tuple(p["design"][f] for f in fields) for p in picks)
    return [counts[combination] for combination in itertools.product(*(levels[f] for f in fields))]


def score(picks: list[dict], levels: dict) -> tuple[bool, float]:
    """Whether every table is as even as 18 versions allow, and how far the tables are from even overall."""
    even, distance = True, 0.0
    for fields in EVEN_ON:
        counts = row(picks, fields, levels)
        even = even and max(counts) - min(counts) <= (0 if len(picks) % len(counts) == 0 else 1)
        distance += sum((n - len(picks) / len(counts)) ** 2 for n in counts)
    return even, distance


def draw(versions: list[dict], levels: dict) -> list[dict]:
    by_cell = collections.defaultdict(dict)
    for v in versions:
        scenario, cell = v["id"].split("_")
        by_cell[cell][scenario] = v
    cells, scenarios = sorted(by_cell), sorted({v["scenario"] for v in versions})
    picked = lambda slots: [by_cell[c][s] for c, s in zip(cells, slots)]
    rng = random.Random(SEED)
    while True:
        slots = scenarios + rng.sample(scenarios, 2)
        rng.shuffle(slots)
        even, distance = score(picked(slots), levels)
        for _ in range(MOVES_PER_START):
            if even:
                return picked(slots)
            trial = slots[:]
            i, j = rng.sample(range(len(cells)), 2)
            if slots.count(slots[i]) == 2 and rng.random() < 0.5:  # another scenario takes this one's spare place
                trial[i] = rng.choice([s for s in scenarios if slots.count(s) == 1])
            else:
                trial[i], trial[j] = slots[j], slots[i]
            trial_even, trial_distance = score(picked(trial), levels)
            if trial_distance <= distance:
                slots, even, distance = trial, trial_even, trial_distance


if __name__ == "__main__":
    versions = json.loads((HERE / "data/versions.json").read_text())
    levels = {f: sorted({v["design"][f] for v in versions}) for fields in EVEN_ON for f in fields}
    picks = draw(versions, levels)
    ids = [p["id"] for p in picks]
    (HERE / "data/sonnet-user-set.json").write_text(json.dumps({"seed": SEED, "versions": ids}, indent=1))
    print(",".join(ids))
    for fields in EVEN_ON:
        print(" x ".join(fields), row(picks, fields, levels))
    print("scenarios", dict(sorted(collections.Counter(p["scenario"] for p in picks).items())))
