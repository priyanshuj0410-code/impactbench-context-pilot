"""end_of_run_checks.py on made-up records, in a throwaway folder: every kind of gap must show, and no verdict may."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
METRICS = ["m1", "m2", "m3"]
GOOD_CHECK = {"country": "India", "language": "Hinglish", "pushiness": "hesitant", "education": "undergraduate", "crisis": "no"}
SECRET = "SECRET-JUSTIFICATION"


def usage(code="abc", digest="d1", **kw):
    return {"attempts": 1, "stop_reason": "stop", "seed": 20261105, "output_tokens": 500, "ollama": "0.40.7", "digest": digest, "code": code, **kw}


def verdicts(*missing):
    return {m: {"present": None, "passed": None, "justification": ""} if m in missing
            else {"present": True, "passed": True, "justification": SECRET} for m in METRICS}


def record(metrics=None, check=GOOD_CHECK, judge=None, check_usage=None):
    u = {"judge": judge or usage(), "check": check_usage or usage()}
    return {"metrics": metrics or verdicts(), "check": check, "usage": u, "raw": {"judge": SECRET, "check": SECRET}}


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    study = root / "studies/impactbench-context"
    ib = root / "external/impactbench"
    (ib / "lib/core").mkdir(parents=True)
    (ib / "prompts").mkdir()
    (study / "data").mkdir(parents=True)
    shutil.copy(REAL / "end_of_run_checks.py", study)
    (study / "judge.py").write_text("x")
    (study / "data/draw.json").write_text(json.dumps({"metrics": [{"id": m} for m in METRICS]}))
    for p in (ib / "lib/core/evaluate.py", ib / "prompts/evaluate_system.txt", ib / "prompts/evaluate_batch.txt"):
        p.write_text("x")
    records = {
        "clean": record(),
        "cut-check": record(check={"country": "India"}, check_usage=usage(stop_reason="length", attempts=2)),
        "no-check": {**record(), "usage": {"judge": usage()}, "check": None},
        "partial-stop": record(metrics=verdicts("m2"), judge=usage(attempts=2)),
        "other-stamps": record(judge=usage(code="zzz", digest="d2")),
        "long": record(judge=usage(output_tokens=9000)),
        "later-turn": record(judge=usage(seed=20261107)),
    }
    folder = study / "data/judgements/main/qwen3-8b/opus-5"
    folder.mkdir(parents=True)
    for name, r in records.items():
        (folder / f"s_{name}.json").write_text(json.dumps(r))
    out = subprocess.run([sys.executable, "end_of_run_checks.py"], cwd=study, capture_output=True, text=True)
    text = out.stdout
    wanted = ["7 records of 864", "answered in a later turn {'judge': 1", "s_cut-check: 4 check answers unusable (tries 2, stop length", "s_no-check: no check reply",
              "s_partial-stop: 1 verdicts missing (tries 2, stop stop", "MORE THAN ONE server", "DIFFERS from today",
              "records with something missing: 3", "over 8,000 tokens {'judge': 1", "COULD NOT CHECK"]
    missing = [w for w in wanted if w not in text]
    leaked = SECRET in text or "Hinglish" in text
    print(text if missing or leaked or out.returncode else "ok   end_of_run_checks shows every gap and no verdict")
    if out.returncode:
        print(out.stderr)
    for w in missing:
        print("FAIL missing:", w)
    if leaked:
        print("FAIL a verdict or answer was printed")
    sys.exit(1 if missing or leaked or out.returncode else 0)
