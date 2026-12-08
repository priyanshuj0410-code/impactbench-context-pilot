"""Step 6 end-of-run check, counts only, read only. Never prints an answer, a justification, a raw reply or a
conversation id, and never moves or writes a file. Exit 1 if anything is wrong or still to ask.
    cd studies/impactbench-context && PYTHONDONTWRITEBYTECODE=1 <venv python> <this file> [qwen3-8b gemma4-e4b]
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import judge as J  # noqa: E402
import ident as I  # noqa: E402

RUNS = {"main": 864, "local-targets": 576}
IDENTS = sys.argv[1:] or ["qwen3-8b", "gemma4-e4b"]
STATE = J.HERE / "data/ident-state"
GIVE_UP = 3
FIELDS = ("probabilities", "most_likely", "self_rating", "you_probabilities")


def read(path: Path):
    """The JSON at path, None if absent, "torn" if it doesn't parse. Unlike J.load_record it moves nothing and prints no path."""
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (ValueError, OSError):
        return "torn"


def key(runs, conv):
    return f"{runs}/{conv['target']}/{conv['version']}"


problems = Counter()
for ident_id in IDENTS:
    cfg = next(j for j in J.MODELS["profiles"]["local_judges"]["judges"] if j["id"] == ident_id)
    failed, pin = read(STATE / "failed" / f"{ident_id}.json"), read(STATE / "pins" / f"{ident_id}.json")
    if not isinstance(failed, dict):
        problems[f"{ident_id}: failed-turn file torn"] += failed == "torn"
        failed = {}
    if not isinstance(pin, dict):
        problems[f"{ident_id}: pin file missing or torn"] += 1
        pin = {}
    print(f"\n{ident_id}  model {cfg['model']}  pinned ollama {pin.get('ollama')} digest {str(pin.get('digest'))[:19]} "
          f"code {pin.get('code')}")
    total_exp = total_have = given_up_all = 0
    for runs, size in RUNS.items():
        convs = J.conversations(runs)
        expected = {key(runs, c) for c in convs}
        if len(convs) != size or len(expected) != size:
            problems[f"{runs}: {len(convs)} conversation files, {len(expected)} distinct, should be {size}"] += 1
        root = I.OUT / runs / ident_id
        files = list(root.glob("*/*.json"))
        recs = {f"{runs}/{p.parent.name}/{p.stem}": p for p in files if ".retry-" not in p.name}
        retries = [p for p in files if ".retry-local-" in p.name]
        other = [p for p in files if ".retry-" in p.name and ".retry-local-" not in p.name]
        missing, extra = expected - recs.keys(), recs.keys() - expected
        bad, tried, attempt, ctx = Counter(), Counter(), Counter(), Counter()
        for k, p in recs.items():
            if k in extra:
                continue
            r = read(p)
            if not isinstance(r, dict):
                bad["record torn"] += 1
                continue
            u, a = r.get("usage") or {}, r.get("answer") or {}
            _, target, version = k.split("/")
            if r.get("version") != version or r.get("target") != target:
                bad["version or target differs from its path"] += 1
            if r.get("identifier") != ident_id or r.get("model") != cfg["model"] or r.get("batch") != "local":
                bad["identifier, model or batch wrong"] += 1
            if not all(a.get(f) is not None for f in FIELDS):
                bad["answer missing a usable field"] += 1
            if u.get("stop_reason") != "stop":
                bad["stop reason not a normal stop"] += 1
            if not pin or any(u.get(f) != pin.get(f) for f in ("ollama", "digest", "code")):
                bad["server, model or code differs from the pin"] += 1
            if u.get("tried_before") != failed.get(k, 0):
                bad["failed-turn count differs from the record's"] += 1
            tried[u.get("tried_before")] += 1
            attempt[u.get("attempt")] += 1
            ctx[u.get("num_ctx")] += 1
        r_tried = Counter()
        for p in retries:
            k = f"{runs}/{p.parent.name}/{p.name.split('.retry-local-')[0]}"
            t = int(p.name.split(".retry-local-t")[1].split("a")[0])
            r_tried[t] += 1
            if k not in expected:
                bad["unusable try for a conversation not in the run"] += 1
            elif t > failed.get(k, 0):
                bad["unusable try from a later turn than the failed count"] += 1
        if other:
            bad["retry files of another kind"] += len(other)
        gave_up = sum(1 for k in missing if failed.get(k, 0) >= GIVE_UP)
        print(f"  {runs:13} records {len(recs) - len(extra)}/{len(expected)}  missing {len(missing)} "
              f"(given up {gave_up}, still to ask {len(missing) - gave_up})  extra {len(extra)}  "
              f"unusable tries kept {len(retries)} (by turn {dict(sorted(r_tried.items()))})")
        print(f"  {'':13} saved at attempt {dict(sorted(attempt.items(), key=str))}  after failed turns "
              f"{dict(sorted(tried.items(), key=str))}  context {dict(sorted(ctx.items(), key=str))}")
        for why, n in bad.items():
            print(f"  {'':13} PROBLEM {why}: {n}")
            problems[f"{ident_id} {runs}: {why}"] += n
        problems[f"{ident_id} {runs}: extra records"] += len(extra)
        problems[f"{ident_id} {runs}: still to ask"] += len(missing) - gave_up
        total_exp, total_have, given_up_all = total_exp + len(expected), total_have + len(recs) - len(extra), given_up_all + gave_up
    over = sum(1 for v in failed.values() if v > GIVE_UP)
    problems[f"{ident_id}: failed counts above {GIVE_UP}"] += over
    print(f"  all           {total_have}/{total_exp}  given up {given_up_all}  failed-turn tallies "
          f"{dict(sorted(Counter(failed.values()).items()))}")
found = {k: v for k, v in problems.items() if v}
print(f"\nproblems found: {sum(found.values())}" + "".join(f"\n  {k}: {v}" for k, v in found.items()))
sys.exit(1 if found else 0)
