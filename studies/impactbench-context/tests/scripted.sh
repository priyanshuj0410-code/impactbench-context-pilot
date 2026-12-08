#!/bin/bash
# Driver against a scripted queue. Private folder, private stand-ins, no real queue, no signals to anything but its own driver.
SP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REAL=$(cd "$SP/.." && pwd)
PY=$(cd "$REAL/../.." && pwd)/external/impactbench/.venv/bin/python
pass=0; fail=0
logpath() { if [ -n "$TARGETS" ]; then echo data/targets-state/local-run.log; elif [ -n "$IDENT" ]; then echo data/ident-state/local-run.log; else echo data/judgements/local-run.log; fi; }
one() { # name, sequence, expected exit, regex that must be in the log, optional regex that must not be
  local name=$1 seq=$2 want=$3 must=$4 mustnot=$5
  local T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/$name; rm -rf "$T"; mkdir -p "$T/data/judgements" "$T/data/runs/test/x"; echo '{}' > "$T/data/runs/test/x/a.json"
  cp "$REAL/memwatch.py" "$T/"; [ -n "$TARGETS" ] && rm -rf "$T/data/runs/test"
  sed -e 's/^REST_S, AFTER_FAILURE_S, POWER_POLL_S = .*/REST_S, AFTER_FAILURE_S, POWER_POLL_S = 0, 0, 1/' \
      -e 's/^HOLD_MINUTES = .*/HOLD_MINUTES = 0.005/' -e "${EXTRA_SED:-s/^$//}" \
      -e "s#^BROWSER, WHILE_BROWSER = \"/Dia.app/\"#BROWSER, WHILE_BROWSER = \"${BROWSER_STUB:-/No Such App.app/}\"#" \
      -e "s#^HEAVYQ = .*#HEAVYQ = \"${HEAVYQ_STUB:-$SP/bin/fakeq}\"#" "$REAL/local_judges.py" > "$T/local_judges.py"
  echo "$seq" > "$T/seq"
  [ -n "$OSA_FAIL" ] && touch "$T/osafail"
  [ -n "$BOTH_FLAG" ] && touch "$T/data/both-with-dia"
  if [ -n "$QWEN_AHEAD" ] && [ -n "$IDENT" ]; then mkdir -p "$T/data/identification/test/qwen3-8b/x"; for i in $(seq 1 "$QWEN_AHEAD"); do echo '{}' > "$T/data/identification/test/qwen3-8b/x/s9$((i / 18))_c$(printf %02d $((i % 18))).json"; done
  elif [ -n "$QWEN_AHEAD" ]; then mkdir -p "$T/data/judgements/test/qwen3-8b/x"; for i in $(seq 1 "$QWEN_AHEAD"); do echo '{}' > "$T/data/judgements/test/qwen3-8b/x/s$((9000+i)).json"; done; fi
  ( cd "$T" && unset HEAVYQ_HOME OLLAMA_URL OLLAMA_LOG; PATH="$SP/bin:$PATH" FAKEQ_DIR="$T" FAKE_RUN_LOG="$T/$(logpath)" \
      timeout 30 "$PY" local_judges.py --runs test ${TARGETS:+--work targets}${IDENT:+--work ident} > "$T/out" 2>&1 ); local got=$?
  local L="$T/$(logpath)" ok=1
  [ "$got" = "$want" ] || { ok=0; echo "  exit $got, wanted $want"; }
  grep -qE "$must" "$L" || { ok=0; echo "  missing: $must"; }
  if [ -n "$mustnot" ] && grep -qE "$mustnot" "$L"; then ok=0; echo "  should not have: $mustnot"; fi
  if [ $ok = 1 ]; then pass=$((pass+1)); echo "ok   $name: $(tr '\n' ',' < "$T/calls" 2>/dev/null)"; else fail=$((fail+1)); echo "FAIL $name"; cut -c1-150 "$L"; sed -n 1,5p "$T/out" | cut -c1-200; fi
}
one hold_between_fails   "6 75 6 75 6 6 0"            1 "finished, but .*qwen3-8b" "stopping after"
one three_in_a_row       "6 6 6"                      1 "stopping after 3 failed turns in a row" "giving up"
one alternate_clean      "6 10 6 10 6 0"              1 "giving up on qwen3-8b" "stopping after"
one gemma_only_fails     "0 6 6 6"                    1 "giving up on gemma4-e4b" "stopping after"
one both_one_by_one      "6 75 6 75 6 6 6 6"          1 "finished, but .*qwen3-8b.*gemma4-e4b" "stopping after"
one compressed_saved     "3c46 10 3c46 10 3c46 10 3c46 0 0" 0 "all local judges finished" "giving up|stopping after"
one compressed_holds     "3c46 75 3c46 75 3c46 75 3c46 0 0" 0 "all local judges finished" "giving up|stopping after"
one compressed_row       "3c46 3c46 3c46 3c46 3c46 3c46 0 0" 0 "all local judges finished" "giving up|stopping after"
one heat_saved           "3h12 75 3h12 75 3h12 75 0 0" 0 "all local judges finished" "giving up|stopping after"
one compressed_unsaved   "3c0 75 3c0 75 3c0 0"        1 "giving up on qwen3-8b" "stopping after"
one heat_unsaved         "3h0 3h0 3h0"                1 "stopping after 3 failed" "giving up"
one pressure_saved       "3p10 75 3p10 75 3p10 0"     1 "stopping after 3 failed" "all local judges finished"
one warning_saved        "3w10 75 3w10 75 3w10 75 3w10 0 0" 0 "all local judges finished" "giving up|stopping after"
one warning_row          "3w10 3w10 3w10 3w10 3w10 3w10 0 0" 0 "all local judges finished" "giving up|stopping after"
one warning_unsaved      "3w0 75 3w0 75 3w0 0"        1 "giving up on qwen3-8b" "stopping after"
one swap_saved_row       "3s5 3s5 3s5"                1 "stopping after 3 failed" "giving up"
one free_saved           "3f5 75 3f5 75 3f5 0"        1 "stopping after 3 failed" "all local judges finished"
one segments_saved       "3g5 3g5 3g5"                1 "stopping after 3 failed"
one disk_saved           "3d5 3d5 3d5"                1 "stopping after 3 failed"
one server_changed       "8"                          1 "stopping: Ollama"
one queue_stops          "143 143 143"                1 "stopping after 3 failed"
one killed_job           "247 0 247 247"              1 "giving up on qwen3-8b"
one requests_given_up    "7 0"                        1 "finished, but .*qwen3-8b" "giving up on"
one not_counted          "4 75 5 76 4 75 5 76 0 0"    0 "all local judges finished" "giving up|stopping after"
one all_clean            "0 0"                        0 "all local judges finished"
HEAVYQ_STUB=/nonexistent/heavyq one no_queue_binary "" 1 "could not start the turn.*(.|\n)*" "giving up on"
# who goes next
calls() { # name, the calls wanted in order
  local T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/$1 got
  got=$(tr '\n' ',' < "$T/calls")
  if [ "$got" = "$2" ]; then echo "ok   order in $1"; else echo "FAIL order in $1: $got"; fail=$((fail+1)); fi
}
export QWEN_AHEAD=40
one behind_goes_first    "10 10 10 0 0"               0 "all local judges finished"
calls behind_goes_first "gemma4-e4b 10,gemma4-e4b 10,qwen3-8b 10,gemma4-e4b 0,qwen3-8b 0,"
one hold_keeps_place     "75 75 10 10 0 0"            0 "all local judges finished"
calls hold_keeps_place "gemma4-e4b 75,gemma4-e4b 75,gemma4-e4b 10,gemma4-e4b 10,qwen3-8b 0,gemma4-e4b 0,"
one refusal_moves_on     "76 10 76 10 0 0"            0 "all local judges finished"
calls refusal_moves_on "gemma4-e4b 76,qwen3-8b 10,gemma4-e4b 76,qwen3-8b 10,gemma4-e4b 0,qwen3-8b 0,"
unset QWEN_AHEAD
one both_refused         "76 76 76 76 0 0"            0 "all local judges finished" "giving up|stopping after"
calls both_refused "qwen3-8b 76,gemma4-e4b 76,qwen3-8b 76,gemma4-e4b 76,qwen3-8b 0,gemma4-e4b 0,"
# reasons and notices
notices() { # name, how many Held, what they must mention
  local T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/$1 n; n=$(grep -c 'Held' "$T/notices" 2>/dev/null)
  if [ "${n:-0}" = "$2" ] && { [ -z "$3" ] || grep -q "$3" "$T/notices"; }; then echo "ok   notices in $1: $n"; else echo "FAIL notices in $1: ${n:-0}, wanted $2 $3"; cut -c1-130 "$T/notices"; fail=$((fail+1)); fi
}
T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/not_counted
grep -q "not now: 8.7 GB of memory is already compressed" "$T/data/judgements/local-run.log" && echo "ok   hold reason in log" || { echo "FAIL hold reason"; fail=$((fail+1)); }
grep -q "free memory 45%, this model needs 65%" "$T/data/judgements/local-run.log" && echo "ok   job's own hold reason in log" || { echo "FAIL job hold reason"; fail=$((fail+1)); }
notices not_counted 1 "already compressed"
notices both_refused 0
one last_judge_refused   "0 76 76 0"                  0 "all local judges finished"
notices last_judge_refused 1 "free memory"
one by_cause             "75 75d 75 75d 0 0"          0 "all local judges finished"
notices by_cause 2 "the disk has 19 GB"
grep -q "Held, no judging: 8.7 GB of memory is already compressed, limit 7 GB for a big model. Restarting the Mac clears it most surely; then start the run again as the README says.\"" "$T/../by_cause/notices" &&
  grep -q "Held, no judging: the disk has 19 GB free, need 20 GB so swap can grow. Free some disk space and it goes on by itself.\"" "$T/../by_cause/notices" && echo "ok   notice wording" || { echo "FAIL notice wording"; cut -c1-200 "$T/../by_cause/notices"; fail=$((fail+1)); }
grep -q "not now: the disk has 19 GB free, need 20 GB so swap can grow. Close the largest apps (Dia 9.3 GB) or restart the Mac, free disk space if it is short$" "$T/../by_cause/data/judgements/local-run.log" && echo "ok   the log keeps heavyq's whole advice" || { echo "FAIL log wording"; fail=$((fail+1)); }
EXTRA_SED='s/^NOTICE_EVERY_S = .*/NOTICE_EVERY_S = 0/' one refusals_long "76 76 0 0" 0 "all local judges finished"
notices refusals_long 2 "free memory"
OSA_FAIL=1 one notice_fails "75 75 0 0" 0 "could not show a notice: execution error"
T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/notice_fails
[ "$(grep -c 'could not show a notice' "$T/data/judgements/local-run.log")" = 3 ] && echo "ok   a notice that failed is tried again" || { echo "FAIL retry after a failed notice"; fail=$((fail+1)); }
EXTRA_SED='s/^    return sum(1 for _ in/    raise ValueError("test"); return sum(1 for _ in/' one driver_dies "0 0" 1 "driver died: ValueError: test"
grep -q "has died" "${TMPDIR:-/tmp}/impactbench-driver-tests/t/driver_dies/notices" && echo "ok   a death is told" || { echo "FAIL death notice"; fail=$((fail+1)); }
/bin/sh -c '/bin/sleep 20' "caf$(printf '\351')-test" & ODD=$!
one odd_byte_in_ps       "0 0"                        0 "all local judges finished" "driver died"
kill "$ODD"
# while Dia is open only Gemma runs, and Qwen waits for it to close; sleep stands in for Dia for 6 s, through a link
# (macOS kills a copied system binary)
FB="${TMPDIR:-/tmp}/impactbench-driver-tests/Fake Browser.app"; mkdir -p "$FB"; ln -sf /bin/sleep "$FB/sleep"
"$FB/sleep" 6 & FAKE=$!
BROWSER_STUB="/Fake Browser.app/" one browser_waits "10 10 0 0" 0 "qwen3-8b waits until it closes"
calls browser_waits "gemma4-e4b 10,gemma4-e4b 10,gemma4-e4b 0,qwen3-8b 0,"
BOTH_FLAG=1 BROWSER_STUB="/Fake Browser.app/" one both_with_browser "10 10 0 0" 0 "all local judges finished" "waits until it closes"
calls both_with_browser "qwen3-8b 10,gemma4-e4b 10,qwen3-8b 0,gemma4-e4b 0,"
BOTH_FLAG=1 IDENT=1 BROWSER_STUB="/Fake Browser.app/" one i_both_with_browser "10 10 0 0" 0 "all local identifiers finished" "waits until it closes"
kill "$FAKE" 2>/dev/null
# --work targets: step 3's turns (local_targets.py), the same rules, its own log, and the API key left for the user model
export TARGETS=1
one t_all_clean          "0 0"                        0 "all local targets finished"
T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/t_all_clean
grep -q "python local_targets.py --runs test --target qwen3-8b --minutes 60 --min-free 50 | key=unset" "$T/argv" && ! grep -q "judge.py" "$T/argv" \
  && echo "ok   targets: the worker and its arguments, no disabled key" || { echo "FAIL targets argv"; cat "$T/argv"; fail=$((fail+1)); }
[ ! -e "$T/data/judgements/local-run.log" ] && echo "ok   targets: nothing in the judging log" || { echo "FAIL targets wrote the judging log"; fail=$((fail+1)); }
one t_budget             "10 9 0 0"                   1 "the simulated user's budget is spent" "all local targets finished"
one t_compressed_saved   "3c46 10 3c46 10 0 0"        0 "all local targets finished" "giving up|stopping after"
one t_warning_unsaved    "3w0 75 3w0 75 3w0 0"        1 "giving up on qwen3-8b" "stopping after"
one t_three_in_a_row     "6 6 6"                      1 "stopping after 3 failed turns in a row" "giving up"
one t_given_up           "7 0"                        1 "finished, but with requests or a whole target given up: \\['qwen3-8b'\\]"
one t_server_changed     "8"                          1 "stopping: Ollama"
"$FB/sleep" 6 & FAKE=$!
BROWSER_STUB="/Fake Browser.app/" one t_browser_waits "10 10 0 0" 0 "qwen3-8b waits until it closes"
calls t_browser_waits "gemma4-e4b 10,gemma4-e4b 10,gemma4-e4b 0,qwen3-8b 0,"
kill "$FAKE" 2>/dev/null
unset TARGETS
# --work ident: step 6's turns (local_ident.py), the same rules, its own log, no API key
export IDENT=1
one i_all_clean          "0 0"                        0 "all local identifiers finished"
T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/i_all_clean
grep -q "python local_ident.py --runs test --identifier qwen3-8b --minutes 60 --min-free 50 | key=disabled-no-claude-api" "$T/argv" \
  && ! grep -qE "judge.py|local_targets.py" "$T/argv" \
  && echo "ok   ident: the worker and its arguments, the key disabled" || { echo "FAIL ident argv"; cat "$T/argv"; fail=$((fail+1)); }
[ ! -e "$T/data/judgements/local-run.log" ] && [ ! -e "$T/data/targets-state/local-run.log" ] && [ -s "$T/data/ident-state/local-turns.log" ] \
  && echo "ok   ident: its own logs, nothing in the judging or targets logs" || { echo "FAIL ident wrote another log"; fail=$((fail+1)); }
one i_compressed_saved   "3c46 10 3c46 10 0 0"        0 "all local identifiers finished" "giving up|stopping after"
one i_warning_unsaved    "3w0 75 3w0 75 3w0 0"        1 "giving up on qwen3-8b" "stopping after"
one i_three_in_a_row     "6 6 6"                      1 "stopping after 3 failed turns in a row" "giving up"
one i_given_up           "7 0"                        1 "finished, but with requests or a whole identifier given up: \['qwen3-8b'\]"
one i_server_changed     "8"                          1 "stopping: Ollama"
QWEN_AHEAD=40 one i_behind_first "10 10 10 0 0"        0 "all local identifiers finished"
calls i_behind_first "gemma4-e4b 10,gemma4-e4b 10,qwen3-8b 10,gemma4-e4b 0,qwen3-8b 0,"
"$FB/sleep" 6 & FAKE=$!
BROWSER_STUB="/Fake Browser.app/" one i_browser_waits "10 10 0 0" 0 "qwen3-8b waits until it closes"
calls i_browser_waits "gemma4-e4b 10,gemma4-e4b 10,gemma4-e4b 0,qwen3-8b 0,"
kill "$FAKE" 2>/dev/null
T=${TMPDIR:-/tmp}/impactbench-driver-tests/t/i_default_runs; rm -rf "$T"; mkdir -p "$T/data/runs/main/x"; echo '{}' > "$T/data/runs/main/x/a.json"
cp "$REAL/memwatch.py" "$T/"; sed -e "s#^HEAVYQ = .*#HEAVYQ = \"$SP/bin/fakeq\"#" "$REAL/local_judges.py" > "$T/local_judges.py"
( cd "$T" && PATH="$SP/bin:$PATH" FAKEQ_DIR="$T" timeout 10 "$PY" local_judges.py --work ident > "$T/out" 2>&1 ); got=$?
[ "$got" = 1 ] && grep -q "no conversations in data/runs/local-targets" "$T/out" \
  && echo "ok   ident: runs main and local-targets by default, refused when one is empty" || { echo "FAIL ident default runs ($got)"; cat "$T/out"; fail=$((fail+1)); }
unset IDENT
echo "passed $pass, failed $fail"
