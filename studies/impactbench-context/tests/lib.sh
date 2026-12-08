SP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
F=$SP
REAL=$(cd "$SP/.." && pwd)
mkdir -p "${TMPDIR:-/tmp}/impactbench-driver-tests"
ROOT=$(cd "${TMPDIR:-/tmp}/impactbench-driver-tests" && pwd -P)/e
STUDY=$ROOT/studies/impactbench-context
PY=$(cd "$REAL/../.." && pwd)/external/impactbench/.venv/bin/python
HQ=$HOME/.claude/heavy-queue/heavyq
B="$ROOT/external/ollama-0.40.7/Ollama.app/Contents/Resources"
unset OLLAMA_URL OLLAMA_LOG
export HEAVYQ_HOME=$ROOT/queue ANTHROPIC_API_KEY=disabled-no-claude-api
mkdir -p "$HEAVYQ_HOME"
mine() { # this test's processes, by command line or working directory; the real run's are in neither
  ps -axo pid=,command= | grep -E "ImpactBench local judge|judge.py local|local_judges.py|/bin/sleep 1000|$ROOT/" | grep -v grep | awk '{print $1}' | while read -r p; do
    case "$(lsof -a -p "$p" -d cwd -Fn 2>/dev/null | grep '^n'):$(ps -p "$p" -o command=)" in "n$ROOT"*|*"$ROOT/"*) echo "$p" ;; esac
  done
}
clean() { for p in $(mine); do kill -KILL "$p" 2>/dev/null; done; }
setup() {
  clean; rm -rf "$ROOT"; mkdir -p "$STUDY/data/judgements" "$ROOT/external/impactbench/lib/core" "$ROOT/external/impactbench/prompts" "$ROOT/queue"
  # a tiny stand-in for ImpactBench's evaluate module: no litellm import, so a test turn costs almost no memory
  touch "$ROOT/external/impactbench/lib/__init__.py" "$ROOT/external/impactbench/lib/core/__init__.py"
  cat > "$ROOT/external/impactbench/lib/core/evaluate.py" <<'PY'
def _batch_prompt(conv, metrics):
    return [{"role": "user", "content": "\n".join("ID: " + m["id"] for m in metrics)}]
def _score(present, typ):
    return {"present": present, "passed": present}
PY
  echo x > "$ROOT/external/impactbench/prompts/evaluate_system.txt"; echo x > "$ROOT/external/impactbench/prompts/evaluate_batch.txt"
  cp "$REAL"/judge.py "$REAL"/memwatch.py "$REAL"/models.yaml "$STUDY/"
  sed -e 's/^REST_S, AFTER_FAILURE_S, POWER_POLL_S = .*/REST_S, AFTER_FAILURE_S, POWER_POLL_S = 1, 1, 1/' \
      -e 's/^JUDGES = .*/JUDGES = [("qwen3-8b", 0), ("gemma4-e4b", 0)]/' "$REAL/local_judges.py" > "$STUDY/local_judges.py"
  cp "$REAL/data/draw.json" "$STUDY/data/"
  for t in opus-5 haiku-5-5; do mkdir -p "$STUDY/data/runs/test/$t"; cp "$REAL/data/runs/main/$t/"s0[1-3]_c0[0-7].json "$STUDY/data/runs/test/$t/"; done
  export HEAVYQ_HOME=$ROOT/queue ANTHROPIC_API_KEY=disabled-no-claude-api
  echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
  mkdir -p "$B"
  cp "$SP/bin/ollama-stand-in" "$B/ollama"; echo "{\"delay\": ${1:-0.3}}" > "$B/fake.json"
}
hotpatch() { # $1 = python expression deciding hot, given t (seconds since this process started) and argv
  cat >> "$STUDY/memwatch.py" <<PY


import sys as _sys
_t0 = time.time()
SUSTAINED_S["hot"] = 1
def _heat():
    t = time.time() - _t0
    argv = " ".join(_sys.argv)
    return 3 if ($1) else 0
PY
}
drv() { (cd "$STUDY" && "$PY" "$F/guard.py" "$1" "$ROOT/driver.out" "$PY" local_judges.py --runs test); }
runlog() { cut -c1-${1:-175} "$STUDY/data/judgements/local-run.log"; }
saved() { for j in qwen3-8b gemma4-e4b; do printf "$j records: "; find "$STUDY/data/judgements/test/$j" -name 's*.json' 2>/dev/null | wc -l | tr -d ' '; done; printf 'replies saved per turns log: '; grep -c 'tries=' "$STUDY/data/judgements/local-turns.log"; }
leftovers() { for p in $(mine); do ps -p "$p" -o pid=,etime=,command= | cut -c1-140; done; }
