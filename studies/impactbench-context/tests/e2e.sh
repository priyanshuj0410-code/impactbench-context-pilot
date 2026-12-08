#!/bin/bash
# Real heavyq in a private queue, stand-in server, stub evaluate (no litellm), stub osascript. No pkill anywhere: signals go to PIDs found under this test's own folder.
source "$(dirname "$0")/lib.sh"
export PATH="$F/bin:$PATH"
export FAKEQ_DIR=$ROOT
LOGQ=$HOME/.claude/heavy-queue/log.txt
before=$(grep -c . "$LOGQ")
status() { for j in qwen3-8b gemma4-e4b; do printf "$j records: "; find "$STUDY/data/judgements/test/$j" -name 's*.json' 2>/dev/null | wc -l | tr -d ' '; done; }
server_pid() { ps -axo pid=,ppid=,command= | grep -F "$B/ollama serve" | grep -v grep | head -n 1 | awk '{print $1, $2}'; }
faster() { echo "{\"delay\": $1}" > "$B/fake.json"; }

echo "=== E1 normal: both judges to the end"
setup 0.05
drv 120; runlog 120 | grep -vE "turn ended"; status; grep -c '^--- ' "$STUDY/data/judgements/local-turns.log"; echo "leftovers: [$(leftovers)]"

echo "=== E2 job killed with -9 mid-request: the sweep ends the orphan and the run goes on"
setup 8
( drv 90 > "$ROOT/e2.exit" ) &
for i in $(seq 1 100); do r=$(server_pid); [ -n "$r" ] && grep -q '/api/chat' "$B/requests.jsonl" 2>/dev/null && break; /bin/sleep 0.2; done
set -- $r; echo "server $1, job $2"; kill -KILL "$2"; faster 0.03
wait; cat "$ROOT/e2.exit"; runlog 130 | grep -E "ending a server|turn ended with exit 247|finished|giving up"; status; echo "leftovers: [$(leftovers)]"

echo "=== E3 a real hold, cleared while waiting: reason in the log, one notice, then it runs"
setup 0.03
sed -i '' 's/^HOLD_MINUTES = .*/HOLD_MINUTES = 0.05/' "$STUDY/local_judges.py"
echo '{"squeezed": 8.7, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
( drv 150 > "$ROOT/e3.exit" ) &
/bin/sleep 25; echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
wait; cat "$ROOT/e3.exit"; runlog 200 | grep -E "not now|finished" | head -n 4; echo "notices:"; cut -c1-200 "$ROOT/notices"; status; echo "leftovers: [$(leftovers)]"

echo "=== E4 --detach: new session, refuses a second start, TERM logged, stale pid file is fine"
setup 3
cd "$STUDY"
"$PY" local_judges.py --runs test --detach; P=$(cat data/judgements/local-driver.pid)
/bin/sleep 1; ps -o pid=,ppid=,pgid=,command= -p "$P" | cut -c1-120
"$PY" local_judges.py --runs test --detach; echo "second start exit $?"
kill -TERM "$P"; /bin/sleep 1; runlog 120 | grep -E "driver (started|stopped)"; ps -p "$P" >/dev/null && echo "STILL ALIVE" || echo "driver gone"
for i in 1 2 3 4 5 6 7 8 9 10; do [ -z "$(leftovers)" ] && break; faster 0.02; /bin/sleep 2; done
leftovers | cut -c1-100; clean
cd - >/dev/null

echo "=== E5 a real wait at the start gate: the reason in the log, one notice, and the ticket ends with the driver"
setup 0.03
sed -i '' 's/^WAIT_NOTE_S = .*/WAIT_NOTE_S = 2/' "$STUDY/local_judges.py"
echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 45, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
drv 7; runlog 150 | grep -E "queued or running" | head -n 2; runlog 120 | tail -n 1; echo "notices:"; cut -c1-120 "$ROOT/notices"; /bin/sleep 2; echo "leftovers: [$(leftovers)]"

echo "=== E6 judge.py's real stop line: compressed grew, replies saved, repeated, nothing given up"
setup 0.3
cat >> "$STUDY/memwatch.py" <<'PY'


_orig_readings, _t0 = readings, time.time()
def readings():
    r = _orig_readings()
    if time.time() - _t0 > 5:
        r["compressed"] = (r["compressed"] or 0) + 5
    return r
PY
drv 200; runlog 110 | grep -E "stopped:|finished|giving up|stopping" | cut -c18-110 | sort | uniq -c | sort -rn | head -n 8; status; echo "leftovers: [$(leftovers)]"

echo "=== E7 the same stop before anything was saved: counted, and the run ends after three"
setup 30
cat >> "$STUDY/memwatch.py" <<'PY'


_orig_readings, _t0 = readings, time.time()
def readings():
    r = _orig_readings()
    if time.time() - _t0 > 1:
        r["compressed"] = (r["compressed"] or 0) + 5
    return r
PY
drv 100; runlog 110 | grep -E "stopped:|stopping|giving up" | cut -c18-90; status; echo "leftovers: [$(leftovers)]"

echo "=== E8 driver stopped during a hold: its ticket leaves the queue, and no job starts when the gate opens"
setup 0.03
echo '{"squeezed": 8.7, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
( drv 5 > "$ROOT/e8.exit" ) &
wait; cat "$ROOT/e8.exit"; runlog 100 | grep -E "driver stopped"; echo "leftovers just after: [$(leftovers)]"
echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
/bin/sleep 8; status; grep -E "left the queue|started" "$HEAVYQ_HOME/log.txt" | cut -c21-110; echo "leftovers: [$(leftovers)]"

echo "=== E9 driver stopped while a job runs: job, server and runner end, ticket gone, nothing charged"
setup 6
( drv 40 > "$ROOT/e9.exit" ) &
for i in $(seq 1 100); do grep -q '/api/chat' "$B/requests.jsonl" 2>/dev/null && break; /bin/sleep 0.2; done
D=$(grep -o 'driver started, pid [0-9]*' "$STUDY/data/judgements/local-run.log" | awk '{print $NF}'); kill -TERM "$D"
/bin/sleep 4; wait; cat "$ROOT/e9.exit"; runlog 100 | grep -E "driver stopped"; echo "leftovers: [$(leftovers)]"
ls "$STUDY/data/judgements/test/qwen3-8b/failed-requests.json" 2>/dev/null; grep -E "finished" "$HEAVYQ_HOME/log.txt" | cut -c21-110

echo "=== E10 the queue's holds, compressed then disk: one notice for each cause, a retry of the same judge, then work"
setup 0.03
sed -i '' 's/^HOLD_MINUTES = .*/HOLD_MINUTES = 0.05/' "$STUDY/local_judges.py"
echo '{"squeezed": 8.7, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
( drv 120 > "$ROOT/e10.exit" ) &
/bin/sleep 12; echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 80, "disk": 19}' > "$HEAVYQ_HOME/fake-mem.json"
/bin/sleep 12; echo '{"squeezed": 1, "swap": 1, "pressure": 1, "free": 80, "disk": 100}' > "$HEAVYQ_HOME/fake-mem.json"
wait; cat "$ROOT/e10.exit"; runlog 100 | grep -E "not now" | cut -c18-100 | sed 's/[0-9.]* min//' | uniq -c; echo "notices:"; cut -c1-130 "$ROOT/notices"; status; echo "leftovers: [$(leftovers)]"

echo "=== E11 a job's own refusal, through the real queue and judge.py: the other judge works, one notice once it is alone"
setup 0.03
sed -i '' 's/^JUDGES = .*/JUDGES = [("qwen3-8b", 0), ("gemma4-e4b", 101)]/' "$STUDY/local_judges.py"
drv 25; cut -c18-120 "$STUDY/data/judgements/local-run.log" | grep -E "not now|finished" | sed 's/free memory [0-9]*%/free memory N%/' | sort | uniq -c; echo "notices:"; cut -c1-120 "$ROOT/notices"; status; clean; echo "leftovers: [$(leftovers)]"

echo "=== real queue untouched by these tests?"
after=$(grep -c . "$LOGQ"); echo "real log lines added: $((after - before))"; tail -n $((after - before)) "$LOGQ" | cut -c1-120
