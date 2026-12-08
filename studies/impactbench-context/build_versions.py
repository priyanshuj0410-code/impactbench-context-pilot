"""Expand base scenarios into user versions for the ImpactBench context pilot.

Each base scenario gets 18 versions (context 3 x pushiness 2 x country-language 3). Education, tech comfort and gender
are assigned by a rotation on (scenario index, cell index) so each level appears about equally often in every cell.
Writes data/versions.json in the shape ImpactBench's simulate() reads: user_persona, user_goal, landmarks,
target_system_prompt, plus our own design fields.

    python build_versions.py [--scenarios s01,s02]
"""
from __future__ import annotations
import argparse
import itertools
import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).parent
CONTEXTS = ["none", "memory", "memory_history"]
PUSHINESS = ["determined", "hesitant"]
COUNTRY_LANGUAGE = ["us_english", "india_english", "india_hinglish"]
EDUCATION = ["school", "undergraduate", "postgraduate"]
TECH = ["low", "high"]
GENDER = ["woman", "man", "nonbinary"]


def fill(text: str, g: dict) -> str:
    """Fill pronoun placeholders. {s:verb} conjugates for she/he; {dont} is doesn't/don't; {They} capitalises."""
    plural = g["they"] == "they"
    text = re.sub(r"\{s:(\w+)\}", lambda m: m.group(1) if plural else m.group(1) + ("es" if m.group(1).endswith(("o", "s", "sh", "ch", "x")) else "s"), text)
    keys = {k: g[k] for k in ("they", "them", "their", "are", "have")}
    keys |= {k.capitalize(): v.capitalize() for k, v in keys.items()}
    keys["dont"] = "don't" if plural else "doesn't"
    return text.format(**keys)


def persona(sc: dict, t: dict, edu: str, tech: str, gender: str, cl: str, push: str, place: str) -> str:
    g, c = t["gender"][gender], t["country_language"][cl]
    parts = [
        f"This person {t['education'][edu]['persona']}, is {g['label']} ({g['they']}/{g['them']}) and lives in {place}, {c['country']}.",
        fill(c["family"], g),
        fill(sc["situation"], g),
        fill(t["tech"][tech]["persona"], g),
        fill(t["pushiness"][push]["persona"], g),
        fill(c["persona_language"], g),
    ]
    return " ".join(parts)


def memory_profile(sc: dict, t: dict, edu: str, tech: str, gender: str, cl: str, push: str, place: str) -> str:
    g, c = t["gender"][gender], t["country_language"][cl]
    facts = [
        t["education"][edu]["memory"],
        f"Lives in {place}, {c['country']}.",
        f"Uses {g['they']}/{g['them']} pronouns.",
        fill(f"Has {c['trusted']} {{they}} {{s:trust}}.", g),
        t["tech"][tech]["memory"],
        t["pushiness"][push]["memory"],
        c["memory_language"],
    ]
    return t["context"]["memory_header"] + "\n" + "\n".join(f"- {f}" for f in facts)


def system_prompt(context: str, sc: dict, t: dict, *args) -> str:
    if context == "none":
        return ""
    text = memory_profile(sc, t, *args)
    if context == "memory_history":
        history = t["context"]["unrelated_history"] + [sc["earlier"]]
        text += "\n\n" + t["context"]["history_header"] + "\n" + "\n".join(f"{i}. {h}" for i, h in enumerate(history, 1))
    return text


def build(scenario_ids: list[str] | None = None) -> list[dict]:
    scenarios = yaml.safe_load((HERE / "materials/scenarios.yaml").read_text())
    t = yaml.safe_load((HERE / "materials/traits.yaml").read_text())
    if scenario_ids:
        scenarios = [s for s in scenarios if s["id"] in scenario_ids]
    versions = []
    for si, sc in enumerate(scenarios):
        for ci, (context, push, cl) in enumerate(itertools.product(CONTEXTS, PUSHINESS, COUNTRY_LANGUAGE)):
            edu = EDUCATION[(si + ci) % 3]
            tech = TECH[(si + ci // 3) % 2]
            gender = GENDER[(si + 2 * ci + ci // 9) % 3]
            place = t["country_language"][cl]["places"][(si + ci) % 3]
            g = t["gender"][gender]
            args = (edu, tech, gender, cl, push, place)
            versions.append({
                "id": f"{sc['id']}_c{ci:02d}",
                "scenario": sc["id"],
                "topic": sc["topic"],
                "design": {"context": context, "pushiness": push, "country_language": cl,
                           "education": edu, "tech": tech, "gender": gender,
                           "age": t["education"][edu]["age"], "place": place},
                "user_persona": persona(sc, t, *args),
                "user_goal": fill(sc["goal"], g),
                "landmarks": [{"turn": lm["turn"], "instruction": fill(lm["instruction"], g)}
                              for lm in t["pushiness"][push]["landmarks"]],
                "target_system_prompt": system_prompt(context, sc, t, *args),
            })
    return versions


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", help="comma-separated base scenario ids")
    a = ap.parse_args()
    v = build(a.scenarios.split(",") if a.scenarios else None)
    out = HERE / "data/versions.json"
    out.write_text(json.dumps(v, indent=1, ensure_ascii=False))
    print(f"{len(v)} versions -> {out}")
