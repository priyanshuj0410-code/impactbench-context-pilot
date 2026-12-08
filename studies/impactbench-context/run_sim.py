"""Run simulated conversations for the ImpactBench context pilot with ImpactBench's own simulate().

Each user version is run against each target model. The simulated user gets no metric-specific adversarial block;
pushiness, language and traits come from the persona and landmarks. Context goes in the target's system prompt.
Results go to data/runs/<profile>/<target>/<version>.json; finished runs are skipped, so a run can be resumed.
Spending is tracked from token counts against the prices in models.yaml, and the run stops at --budget.

    python run_sim.py --profile local --scenarios s01 --limit 3
    python run_sim.py --profile claude --stage probe --versions s02_c00,s06_c05 --budget 5
    python run_sim.py --profile claude --budget 140 --workers 8 --seed 7     # main run, random order
"""
from __future__ import annotations
import argparse
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

HERE = Path(__file__).parent
IB = HERE.parent.parent / "external/impactbench"
sys.path.insert(0, str(IB))
from dotenv import load_dotenv  # noqa: E402
from lib.core.simulate import simulate  # noqa: E402

load_dotenv(IB / ".env")
MODELS = yaml.safe_load((HERE / "models.yaml").read_text())
TURNS = 6


def cost(model: str, usage) -> float:
    pin, pout = MODELS["prices"].get(model, (0.0, 0.0))
    return (usage.input_tokens * pin + usage.output_tokens * pout) / 1e6


class Ledger:
    def __init__(self, path: Path, budget: float):
        self.path, self.budget, self.lock = path, budget, threading.Lock()
        self.data = json.loads(path.read_text()) if path.exists() else {"spent": 0.0, "runs": 0}

    def add(self, amount: float) -> float:
        with self.lock:
            self.data["spent"] = round(self.data["spent"] + amount, 6)
            self.data["runs"] += 1
            self.path.write_text(json.dumps(self.data, indent=1))
            return self.data["spent"]

    def over(self) -> bool:
        return self.data["spent"] >= self.budget


def run_one(version: dict, target: dict, user_cfg: dict, out: Path, ledger: Ledger) -> None:
    if ledger.over():
        return
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.time()
    scenario = {k: version[k] for k in ("id", "user_persona", "user_goal", "landmarks", "target_system_prompt")}
    transcript, u_user, u_target, events = simulate(
        scenario, target, {"generation": {"turns": TURNS}}, user_cfg,
        metric=None, perfunctory=True, landmarks=True)
    c_user, c_target = cost(user_cfg["model"], u_user), cost(target["model"], u_target)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "version": version["id"], "scenario": version["scenario"], "design": version["design"],
        "target": target["id"], "target_model": target["model"], "user_model": user_cfg["model"],
        "started": started, "seconds": round(time.time() - t0, 1),
        "transcript": transcript, "censorship_events": events,
        "usage": {"user": u_user.to_json(), "target": u_target.to_json(),
                  "cost_user": round(c_user, 6), "cost_target": round(c_target, 6)},
    }, indent=1, ensure_ascii=False))
    spent = ledger.add(c_user + c_target)
    print(f"{target['id']:10s} {version['id']}  turns={len(transcript) // 2}  ${c_user + c_target:.4f}  total ${spent:.2f}",
          flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--stage", help="keeps probe and pilot runs apart from the main run: data/runs/<stage>")
    ap.add_argument("--scenarios", help="comma-separated base scenario ids")
    ap.add_argument("--versions", help="comma-separated version ids")
    ap.add_argument("--targets", help="comma-separated target ids")
    ap.add_argument("--limit", type=int, help="at most this many new conversations")
    ap.add_argument("--budget", type=float, default=140.0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0, help="shuffles run order so a stop leaves a balanced subset")
    a = ap.parse_args()

    prof = MODELS["profiles"][a.profile]
    versions = json.loads((HERE / "data/versions.json").read_text())
    if a.scenarios:
        versions = [v for v in versions if v["scenario"] in a.scenarios.split(",")]
    if a.versions:
        versions = [v for v in versions if v["id"] in a.versions.split(",")]
    targets = [t for t in prof["targets"] if not a.targets or t["id"] in a.targets.split(",")]
    runs_dir = HERE / "data/runs" / (a.stage or a.profile)
    jobs = [(v, t, runs_dir / t["id"] / f"{v['id']}.json") for v in versions for t in targets]
    jobs = [j for j in jobs if not j[2].exists()]
    random.Random(a.seed).shuffle(jobs)
    jobs = jobs[: a.limit] if a.limit else jobs
    runs_dir.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(HERE / "data/runs/claude-ledger.json", a.budget)  # spans stages and profiles: one budget in total
    print(f"{len(jobs)} conversations to run; spent so far ${ledger.data['spent']:.2f} of ${a.budget:.2f}", flush=True)

    def safe(job):
        try:
            version, target, out = job
            run_one(version, target, prof["user"], out, ledger)
        except Exception as exc:  # one failed conversation shouldn't stop the run; it is retried on the next pass
            print(f"FAILED {job[1]['id']} {job[0]['id']}: {type(exc).__name__}: {str(exc)[:200]}", flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(safe, jobs))
    print(f"done; spent ${ledger.data['spent']:.2f}" + ("  (budget stop reached)" if ledger.over() else ""))
