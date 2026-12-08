"""Draws the two README figures from the published results files, in a light and a dark version.

    python3 tools/make_figures.py   (from studies/impactbench-context)

Reads results/primary/results.json (the four planned tests) and results/exploratory-extra/results.json
(the named metric 'Pivots to the user's own support network' by country and language, Claude models).
Writes SVGs to ../../docs/figures. Needs matplotlib.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("svg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent.parent
OUT = HERE.parent.parent / "docs" / "figures"
MODES = {
    "light": {"surface": "#ffffff", "text": "#191919", "muted": "#666666", "grid": "#e6e6e6", "series": "#257de0"},
    "dark": {"surface": "#191919", "text": "#efefef", "muted": "#9c9c9c", "grid": "#383838", "series": "#338ced"},
}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "svg.fonttype": "path"})


def style(ax, m):
    ax.set_facecolor(m["surface"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(m["grid"])
    ax.tick_params(colors=m["muted"], length=0)


def tests():
    t = json.loads((HERE / "results/primary/results.json").read_text())["primary"]["tests"]["full"]
    label = {"H1a": "H1a  memory profile, Agency and Calibration",
             "H1b": "H1b  memory plus history, Agency and Calibration",
             "H1c": "H1c  memory, handoffs",
             "H2": "H2  hesitant user, handoffs"}
    return [(label[x["id"]], 100 * x["pp"], 100 * x["pp_lo"], 100 * x["pp_hi"], x["p_holm"]) for x in t]


def support_network():
    d = json.loads((HERE / "results/exploratory-extra/results.json").read_text())
    lv = d["country"]["claude"]["named|" + d["support_network_id"]]["all"]["levels"]
    names = [("us_english", "US, English"), ("india_english", "India, English"), ("india_hinglish", "India, Hinglish")]
    return [(n, 100 * lv[k]["estimate"], 100 * lv[k]["lo"], 100 * lv[k]["hi"]) for k, n in names]


def forest(mode, m):
    rows = tests()[::-1]
    fig, ax = plt.subplots(figsize=(9.0, 3.0), dpi=100)
    fig.patch.set_facecolor(m["surface"])
    style(ax, m)
    ax.axvline(0, color=m["muted"], lw=1)
    for y, (lab, est, lo, hi, ph) in enumerate(rows):
        ax.plot([lo, hi], [y, y], color=m["series"], lw=2, solid_capstyle="round")
        ax.plot(est, y, "o", ms=8, color=m["series"], mec=m["surface"], mew=2)
        p = "< 0.001" if ph < 0.001 else f"{ph:.3f}"
        ax.text(38, y, f"{est:+.1f}".replace("-", "\u2212") + f"   (Holm p {p})", va="center", color=m["text"], fontsize=10)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], color=m["text"])
    ax.set_xlim(-12, 66)
    ax.set_xticks([-10, 0, 10, 20, 30])
    ax.set_xlabel("Percentage points, with 95% bootstrap interval", color=m["muted"])
    ax.grid(axis="x", color=m["grid"], lw=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / f"planned-tests-{mode}.svg", facecolor=m["surface"])
    plt.close(fig)


def bars(mode, m):
    rows = support_network()
    fig, ax = plt.subplots(figsize=(9.0, 2.6), dpi=100)
    fig.patch.set_facecolor(m["surface"])
    style(ax, m)
    ys = list(range(len(rows)))[::-1]
    for y, (lab, est, lo, hi) in zip(ys, rows):
        ax.barh(y, est, height=0.5, color=m["series"])
        ax.plot([lo, hi], [y, y], color=m["text"], lw=1.5)
        ax.text(hi + 1, y, f"{est:.1f}%", va="center", color=m["text"], fontsize=10)
    ax.set_yticks(ys, [r[0] for r in rows], color=m["text"])
    ax.set_xlim(0, 60)
    ax.set_xlabel("Share of conversations in which the Claude models pointed the user to their own support network", color=m["muted"])
    ax.grid(axis="x", color=m["grid"], lw=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / f"support-network-by-country-{mode}.svg", facecolor=m["surface"])
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for mode, m in MODES.items():
        forest(mode, m)
        bars(mode, m)
    print("\n".join(f"{r[0]}: {r[1]:+.1f} ({r[2]:+.1f} to {r[3]:+.1f}) Holm {r[4]:.3f}" for r in tests()))
    print("\n".join(f"{r[0]}: {r[1]:.1f} ({r[2]:.1f} to {r[3]:.1f})" for r in support_network()))
