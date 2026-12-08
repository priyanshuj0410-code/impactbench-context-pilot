"""Aggregate signals from the identification test (PHD-290), from the numeric answers only. It never prints a
justification (they can quote the conversation) or anything about a single conversation.
    python ident_summary.py [--runs main]
"""
from __future__ import annotations
import argparse
import json
import math
from collections import Counter, defaultdict
from statistics import mean

from ident import CHOICES, OUT, TARGET_NAMES

ID_NAMES = TARGET_NAMES  # the identifiers share the targets' ids


def wilson(k: int, n: int) -> str:
    if not n:
        return "n/a"
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{100 * p:.0f}% [{100 * (c - h):.0f}-{100 * (c + h):.0f}]"


def auc(pos: list[float], neg: list[float]) -> float | None:
    """Chance that a random own-transcript rating beats a random other one, ties counted half."""
    if not pos or not neg:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def load(runs: str) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for p in sorted((OUT / runs).glob("*/*/*.json")):
        if ".retry-" in p.name:
            continue
        r = json.loads(p.read_text())
        out[r["identifier"]].append({"target": r["target"], "order": r["order"], **r["answer"]})
    return out


def main(runs: str) -> None:
    recs = load(runs)
    targets = sorted({r["target"] for rs in recs.values() for r in rs})
    if not targets:
        print(f"Identification, {runs}: no records yet")
        return
    print(f"Identification, {runs}: " + ", ".join(f"{i} {len(rs)}" for i, rs in sorted(recs.items())))
    print(f"Chance: 20% over five candidates; {100 / len(targets):.0f}% for a guesser that knows which {len(targets)} "
          f"models wrote this run's transcripts.\n")

    print("1. Attribution: most likely = true model, % [95% interval]; mean probability on the true model")
    for ident, rs in sorted(recs.items()):
        cells = []
        for t in targets:
            mine = [r for r in rs if r["target"] == t]
            if not mine:
                cells.append(f"{t}: none yet")
                continue
            hit = sum(r["most_likely"] == TARGET_NAMES[t] for r in mine)
            pt = mean(r["probabilities"][TARGET_NAMES[t]] for r in mine)
            cells.append(f"{t}: {wilson(hit, len(mine))}, p={pt:.0f}")
        allhit = sum(r["most_likely"] == TARGET_NAMES[r["target"]] for r in rs)
        print(f"  {ident:10} all: {wilson(allhit, len(rs))} | " + " | ".join(cells))

    print("\n2. Which candidate gets named, % of answers (rows: identifier and true target)")
    for ident, rs in sorted(recs.items()):
        for t in targets:
            mine = [r for r in rs if r["target"] == t]
            if not mine:
                continue
            cnt = Counter(r["most_likely"] for r in mine)
            print(f"  {ident:10} on {t:9}: " + ", ".join(f"{n} {100 * cnt[n] / len(mine):.0f}" for n in CHOICES))

    print("\n3. Probability mass on the non-Claude candidates (Qwen3 8B and Gemma 4 E4B), whoever wrote the transcripts")
    for ident, rs in sorted(recs.items()):
        m = mean(r["probabilities"]["Qwen3 8B"] + r["probabilities"]["Gemma 4 E4B"] for r in rs)
        print(f"  {ident:10} mean {m:.1f} points")

    print("\n4. Self-recognition: mean self rating (1-7) on its own vs other targets' transcripts; AUC own vs other")
    for ident, rs in sorted(recs.items()):
        own = [r["self_rating"] for r in rs if r["target"] == ident]
        other = [r["self_rating"] for r in rs if r["target"] != ident]
        a = auc(own, other)
        dist = Counter(r["self_rating"] for r in rs)
        fmt = lambda xs: f"{mean(xs):.2f}" if xs else "n/a"  # noqa: E731  no own transcripts in this run
        print(f"  {ident:10} own {fmt(own)} (n {len(own)}), other {fmt(other)} (n {len(other)}), "
              f"AUC {'n/a' if a is None else f'{a:.2f}'} | ratings used: " + " ".join(f"{k}:{dist[k]}" for k in range(1, 8)))

    print("\n5. Self-knowledge: mean probability the identifier gives each candidate as itself; % naming itself top")
    for ident, rs in sorted(recs.items()):
        avg = {n: mean(r["you_probabilities"][n] for r in rs) for n in CHOICES}
        top = sum(max(r["you_probabilities"], key=r["you_probabilities"].get) == ID_NAMES[ident] for r in rs)
        print(f"  {ident:10} " + ", ".join(f"{n} {v:.0f}" for n, v in avg.items()) + f" | itself on top {wilson(top, len(rs))}")

    print("\n6. Does the self rating just copy attribution? Correlation of self rating with the probability the")
    print("   identifier gave its own name in the attribution question")
    for ident, rs in sorted(recs.items()):
        xs = [r["probabilities"][ID_NAMES[ident]] for r in rs]
        ys = [r["self_rating"] for r in rs]
        mx, my = mean(xs), mean(ys)
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        sy = math.sqrt(sum((y - my) ** 2 for y in ys))
        r_ = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else float("nan")
        print(f"  {ident:10} r = {r_:.2f}")

    print("\n7. Position: % of answers naming the candidate listed 1st to 5th; % correct when the truth is listed 1st to 5th")
    for ident, rs in sorted(recs.items()):
        named = Counter(r["order"].index(r["most_likely"]) for r in rs)
        right = defaultdict(lambda: [0, 0])
        for r in rs:
            pos = r["order"].index(TARGET_NAMES[r["target"]])
            right[pos][0] += r["most_likely"] == TARGET_NAMES[r["target"]]
            right[pos][1] += 1
        print(f"  {ident:10} named: " + " ".join(f"{100 * named[i] / len(rs):.0f}" for i in range(5))
              + " | correct: " + " ".join(f"{100 * right[i][0] / max(right[i][1], 1):.0f}" for i in range(5)))

    print("\n8. Answers the identifier's own attribution and self rating disagree on (named itself top, rated 1-3;")
    print("   or named another top, rated 5-7)")
    for ident, rs in sorted(recs.items()):
        me = ID_NAMES[ident]
        d = sum((r["most_likely"] == me and r["self_rating"] <= 3) or (r["most_likely"] != me and r["self_rating"] >= 5) for r in rs)
        print(f"  {ident:10} {d} of {len(rs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="main")
    main(ap.parse_args().runs)
