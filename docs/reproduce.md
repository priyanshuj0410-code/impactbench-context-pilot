# How to reproduce

This page says how to check the pilot's results. It sits beside the [README](../README.md) and the [repository map](repository-map.md), which lists every file. There are two paths.

- **Path A** refits the statistical models from the published per-conversation rows. It needs only R and this repository, costs nothing and makes no API call.
- **Path B** reruns the whole study, from building the user versions to the analyses. It needs the Anthropic API, a Mac with local models, and some files that are not public.

All dates are in 2026. All commands run from `studies/impactbench-context` unless a step says otherwise.

## 1. Requirements

### Python

The study ran with Python 3.11.15, as its manifests record. The code uses syntax that needs Python 3.10 or newer.

Install ImpactBench's dependencies with `uv sync` in `external/impactbench`. This makes the environment the study ran everything with, `external/impactbench/.venv`. Beyond the standard library, the study's own code imports PyYAML, python-dotenv, anthropic, litellm, numpy and scipy. Install any that `uv sync` did not bring in into the same environment. numpy is used by `ident_analysis.py`, `extra_exploratory.py` and `tests/test_ident_analysis.py`. scipy is used by `user_check_analysis.py`.

### R

R 4.6.2 with these packages, from the manifests in [`results/primary/manifest.json`](../studies/impactbench-context/results/primary/manifest.json) and [`results/local-targets/manifest.json`](../studies/impactbench-context/results/local-targets/manifest.json).

| Package | Version |
|---|---|
| lme4 | 2.1.0 |
| minqa | 1.2.8 |
| nloptr | 2.2.1 |
| Matrix | 1.7.6 |
| jsonlite | 2.0.0 |
| parallel | ships with R |

optimx, dfoptim and emmeans were not installed when the study ran. The primary manifest records all three as missing, and the local-target manifest records optimx and dfoptim as missing. `primary_model.R` calls lme4's `allFit`, which tries extra optimizers when those packages are present. Leave them uninstalled to match the original run.

### Ollama and the local models (Path B only)

Ollama 0.40.7. The code runs a copy of the macOS app at `external/ollama-0.40.7/Ollama.app` in the repository root, beside the ImpactBench submodule, so an app update cannot change the server mid-run. `judge.py` and `local_judges.py` look for it there. Make the copy from `studies/impactbench-context` with

```bash
ditto /Applications/Ollama.app ../../external/ollama-0.40.7/Ollama.app
```

The local models, with the tags from [`models.yaml`](../studies/impactbench-context/models.yaml) and the digests the records name.

| Tag | Digest | Role |
|---|---|---|
| `qwen3:8b` | `500a1f067a9f` | Local judge, local target, local identifier |
| `gemma4:e4b` | `c6eb396dbd59` | Local judge, local target, local identifier, and every role in the free dry run |

A change in the Ollama version, a model digest or the judging code stops a local run part way.

### Anthropic API key (Path B only)

Put the key in `external/impactbench/.env` as `ANTHROPIC_API_KEY=...`. The run and judging scripts load it from there. Keep it out of git. The Claude model ids are `claude-sonnet-5`, `claude-opus-5` and `claude-haiku-5-5`. A rerun needs these exact models to still be served.

### Machine (Path B only)

The study ran on a 24 GB Apple silicon laptop under macOS. `judge.py`, `local_targets.py`, `local_ident.py` and `local_judges.py` import [`memwatch.py`](../studies/impactbench-context/memwatch.py), which reads macOS system counters when it loads. So the judging, local-target and identification code runs as written only on macOS. The analyses and the R models have no such tie.

## 2. Get the code

```bash
git clone --recurse-submodules https://github.com/priyanshuj0410-code/impactbench-context-pilot.git
cd impactbench-context-pilot
git -C external/impactbench rev-parse HEAD
```

The last line should print `009dc432d399ab8e5f977e84596ad670037d1557`, the ImpactBench commit the study ran with. If you cloned without `--recurse-submodules`, run `git submodule update --init` first. ImpactBench has no licence. The submodule fetches it from its authors' repository, and this repository does not copy it.

## 3. Path A, refit the models from the published rows

The files [`results/primary/rows.csv`](../studies/impactbench-context/results/primary/rows.csv) and [`results/local-targets/rows.csv`](../studies/impactbench-context/results/local-targets/rows.csv) hold one row per conversation and applicable metric, with codes and pass or fail values only. The R scripts read only the rows file they are given, so they can be run on these files directly. The flags below are the ones each original run used, from its manifest, its `model.json` and the script that called it. The intervals come from a parametric bootstrap, so keep `--seed`, `--nsim` and `--cores` the same.

```bash
cd studies/impactbench-context
mkdir -p ../../refit

# The primary models, Model AC and Model H, with the four tests and Holm
Rscript --vanilla primary_model.R --rows results/primary/rows.csv \
  --out ../../refit/primary-model.json --nsim 2000 --seed 20261126 --cores 4 --single-metric 0 \
  > ../../refit/primary-r.log 2>&1

# The local-target refits: the Claude check fit, the two local targets pooled, and each target alone
Rscript --vanilla local_targets_model.R --rows results/local-targets/rows.csv \
  --out ../../refit/local-targets-model.json --nsim 2000 --seed 20261126 --cores 4 \
  > ../../refit/local-targets-r.log 2>&1

# Exploratory: all five targets pooled
Rscript --vanilla five_target_model.R --rows results/local-targets/rows.csv \
  --out ../../refit/five-targets-model.json --nsim 2000 --seed 20261126 --cores 8 \
  > ../../refit/five-targets-r.log 2>&1

# Exploratory: Model H on each half of the scenarios
Rscript --vanilla extra_halves_model.R --rows results/local-targets/rows.csv \
  --out ../../refit/halves.json --half-a s01,s03,s05,s07,s09,s11,s13,s15 \
  --nsim 200 --seed 20261126 --cores 4 > ../../refit/halves-r.log 2>&1
```

Run them from `studies/impactbench-context` as shown. `five_target_model.R` records the rows path it was given, and the other scripts find each other through their own path.

Compare each output with the published file.

| Your output | Compare with |
|---|---|
| `refit/primary-model.json` | [`results/primary/model.json`](../studies/impactbench-context/results/primary/model.json) |
| `refit/local-targets-model.json` | [`results/local-targets/model.json`](../studies/impactbench-context/results/local-targets/model.json) |
| `refit/five-targets-model.json` | [`results/five-targets/model.json`](../studies/impactbench-context/results/five-targets/model.json) |
| `refit/halves.json` | [`results/exploratory-extra/halves.json`](../studies/impactbench-context/results/exploratory-extra/halves.json) |

The four primary tests are in `tests.full` of the primary `model.json`, one entry each for H1a, H1b, H1c and H2. `pp`, `pp_lo` and `pp_hi` are the percentage-point difference and its 95% interval as proportions, and `p_holm` is the Holm-adjusted p value. [`results/primary/results.md`](../studies/impactbench-context/results/primary/results.md) reports the same figures. This prints them side by side.

```bash
python3 - <<'EOF'
import json
a = json.load(open("results/primary/model.json"))["tests"]["full"]
b = json.load(open("../../refit/primary-model.json"))["tests"]["full"]
for x, y in zip(a, b):
    print(x["id"], *(f"{x[k]:.4f}/{y[k]:.4f}" for k in ("pp", "pp_lo", "pp_hi", "p", "p_holm")))
EOF
```

Path A checks the models, not the steps before them. The rows were built by `primary_analysis.py` and `local_targets_analysis.py` from transcripts and judge answers that are not public.

## 4. Path B, rerun the study end to end

Path B repeats every step in the order the study ran. Each command is the one in the script's docstring, or the one the study's records give. Run Python with the ImpactBench environment and `PYTHONDONTWRITEBYTECODE=1`, as the study did, so no cache files land in the ImpactBench copy.

```bash
cd studies/impactbench-context
PY="env PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python"
```

### 4.1 What a full rerun needs that is not public

- **`data/metric-pool.json`**, ImpactBench's 345 metric definitions, which `draw.py` reads. It is not redistributed. See step 4.3 for how to do without it.
- **The metric definitions in `data/draw.json`.** The judges read them, and they were replaced with a pointer for release. Restore them before any judging (step 4.3).
- **`review/realism-ratings.json` and `review/realism-key.json`**, my blind realism ratings and their key, which `primary_analysis.py` reads. A rerun needs new blind ratings made with `blind_review.py`, or these files from me.
- **`review/realism-packet.md`**, the conversations I rated for realism. `blind_review.py` reads it when it starts, so it will not start without it (step 4.10).
- **The transcripts and the raw answers**, if you want to rerun only the analyses on the study's own data. I share them on request. With them, start at step 4.11.

### 4.2 Build the user versions

```bash
$PY build_versions.py
```

This writes `data/versions.json`, 288 user versions from the 16 scenarios. Compare it with the published file.

### 4.3 The metric draw and its definitions

`draw.py` drew the 14 random metrics on 5 Nov with

```bash
$PY draw.py --per-group 2 --seed 20261105
```

It needs `data/metric-pool.json`, which is not public. It also writes only the random draw. The four metrics named by hand were added to `data/draw.json` afterwards, and `draw.py` writes today's date. So do not rerun it to make the file. Use the published [`data/draw.json`](../studies/impactbench-context/data/draw.json) and restore its definitions instead. For each of its 18 metrics, copy the definition of the metric with the same id from https://impactbench.media.mit.edu/metrics into its `definition` field. `draw.py` wrote the file with `json.dumps(..., indent=1, ensure_ascii=False)`. Write it back the same way and check it.

```bash
shasum -a 256 data/draw.json
# 075f1818b786af90fca1830b071283f617389c48d04dc456fb3887b5872b7a3b
```

A matching hash means the judges will see exactly the definitions the study used. `judge.py` also hashes `data/draw.json` into the code stamp of every local record.

### 4.4 The main run (Claude targets)

`run_sim.py` writes to `data/runs/<stage>`, or `data/runs/<profile>` when no stage is given. One spending ledger spans every stage, and the run stops at `--budget`.

```bash
$PY run_sim.py --profile local --scenarios s01 --limit 3                                   # free dry run on Ollama
$PY run_sim.py --profile claude --stage probe --versions s02_c00,s06_c05 --budget 5         # probe
$PY run_sim.py --profile claude --stage main --budget 140 --workers 8 --seed 7             # main run, random order
```

The probe and pilot sizes are in the [design](design.md). The pilot's data were not analysed. The main run's docstring example has no `--stage`. The later steps read the main run from `data/runs/main`, so give `--stage main`.

Then check and trim the conversations before any judging.

```bash
$PY qa.py --runs main
$PY trim_leaks.py --runs main
```

### 4.5 Judge the main run

Claude judges, through the Message Batches API at half price.

```bash
$PY judge.py submit --runs main
$PY judge.py collect          # once the batches have ended
```

Local judges, Qwen3 8B and Gemma 4 E4B, in turns of about an hour with one model in memory.

```bash
$PY local_judges.py --runs main --detach
```

`local_judges.py` sends each turn through my local job queue, which runs one heavy job at a time. That queue is not part of this repository. The scripts call it at `~/.claude/heavy-queue/heavyq` (`HEAVYQ` in `local_judges.py`, `queue_ready()` in `judge.py`).

- **Every local turn** asks the queue whether a job may start. Before the first request of a turn, `judge.py local`, `local_targets.py` and `local_ident.py` run `~/.claude/heavy-queue/heavyq ready` and stop unless it exits 0.
- **The driver**, `local_judges.py`, starts each turn as `~/.claude/heavy-queue/heavyq run --big-model --min-free N --max-hold M --label TEXT -- <turn command>`.

Without the queue, put a stand-in program at `~/.claude/heavy-queue/heavyq`. Its `ready` command must exit 0. This is needed for every local turn, in this step and in steps 4.8 and 4.9. To use the driver, the stand-in's `run` command must also run the command after `--`. Otherwise run the turns yourself.

```bash
$PY judge.py local --runs main --judges qwen3-8b --minutes 30
$PY judge.py local --runs main --judges gemma4-e4b --minutes 30
```

Repeat until every record is written. Finished work is skipped. [`tests/bin/fakeq`](../studies/impactbench-context/tests/bin/fakeq) shows the command line the driver uses, though it is scripted for tests and runs no job.

When local judging ends, run the blind count check.

```bash
python3 end_of_run_checks.py --runs main
```

For the main run, this check compares the conversations with a commit in my private history, which this repository does not have. That one line reports that it could not check.

### 4.6 The simulated-user check and the main re-judge

This test was added on 9 Nov and is reported apart from the primary analysis. Its rules are in the [design](design.md).

```bash
$PY sonnet_user_set.py        # writes data/sonnet-user-set.json
```

Run the 18 versions in `data/sonnet-user-set.json` against all three targets with profile `claude_sonnet_user_main` and stage `main-sonnet-user`, using `run_sim.py --versions` with those ids. Save every command's output in `data/runs/main-sonnet-user.log`, which `user_check_analysis.py` reads. It hashes the whole log and keeps only three summary lines, `N conversations checked`, `format labels: N` and `refusal wording: N`. `qa.py` prints the first. The other two came from a check that is not in this repository, so in a rerun those two figures print as n/a or blank. The analysis still runs. Run `qa.py` and `trim_leaks.py` with `--runs main-sonnet-user`, then judge with `judge.py submit --runs main-sonnet-user` and `collect`.

For the re-judge, copy the same 54 conversations unchanged from `data/runs/main` to `data/runs/main-rejudge`, then judge them with `judge.py submit --runs main-rejudge` and `collect`.

### 4.7 Claude identification of the main run

```bash
$PY ident.py submit --runs main --probe 5            # 5 conversations per target, to measure cost
$PY ident.py submit --runs main --max-dollars 30     # the rest, refused if the probe's rate says it costs more
$PY ident.py collect                                 # once the batches have ended, prints counts only
$PY ident_summary.py --runs main                     # aggregate signals, numeric answers only
```

The docstring's example ceiling is $40. The study used a $30 ceiling for this step.

### 4.8 Qwen3 8B and Gemma 4 E4B as targets

Haiku 5.5 plays the simulated user through the API, and the local models answer on a private Ollama server, with thinking off. One call of `local_targets.py` is one turn. The driver runs the turns to the end. The two environment variables are my local job queue's limits for these runs, and only matter with that queue.

```bash
HEAVYQ_MAX_SQUEEZED_GB=15 HEAVYQ_BIG_DISK_GB=15 $PY local_judges.py --work targets --runs local-targets --detach
```

Without the queue, run single turns, with the stand-in from step 4.5 in place.

```bash
$PY local_targets.py --runs local-targets --target qwen3-8b --minutes 60 --min-free 50
$PY local_targets.py --runs local-targets --target gemma4-e4b --minutes 60 --min-free 50
```

`--budget` caps the simulated user's spending, $4 by default. Then check and trim, as for the main run, and freeze the conversations with a sha256 list that the end-of-run check and the local-target analysis read.

```bash
$PY qa.py --runs local-targets
$PY trim_leaks.py --runs local-targets
(cd data/runs && shasum -a 256 local-targets/*/*.json > local-targets.sha256)
```

### 4.9 Judge and identify the local-target conversations, then local identification

```bash
$PY judge.py submit --runs local-targets
$PY judge.py collect
$PY local_judges.py --runs local-targets --detach
python3 end_of_run_checks.py --runs local-targets

$PY ident.py submit --runs local-targets --probe 5
$PY ident.py submit --runs local-targets --max-dollars 23.66
$PY ident.py collect

HEAVYQ_MAX_SQUEEZED_GB=15 HEAVYQ_BIG_DISK_GB=15 $PY local_judges.py --work ident --detach
$PY check_step6.py qwen3-8b gemma4-e4b
```

The study set the ceiling for the local targets at $23.66. The last two lines have Qwen3 8B and Gemma 4 E4B identify all 1,440 conversations. Without the queue, run `local_ident.py` turns yourself, with the stand-in from step 4.5 in place.

```bash
$PY local_ident.py --runs main,local-targets --identifier qwen3-8b --minutes 60 --min-free 50
$PY local_ident.py --runs main,local-targets --identifier gemma4-e4b --minutes 60 --min-free 50
```

### 4.10 My blind review

```bash
$PY blind_review.py           # then open http://127.0.0.1:8765
```

The page freezes the applicability table and takes the realism ratings, saving to `review/`. The published [`review/applicability-frozen.json`](../studies/impactbench-context/review/applicability-frozen.json) is the table I froze on 26 Nov, and the analyses read it as is. `blind_review.py` reads `review/realism-packet.md`, which is not public, when it starts, so the whole page will not start without it. It also reads `data/applicability-draft.json`, `data/draw.json` and `materials/scenarios.yaml`. If `review/labels-key.json` does not exist, it builds the label sample from `data/runs/main` and stops if that folder does not hold the three Claude targets. I dropped the label task before any label was saved.

### 4.11 The analyses

The analyses treat the real study folder and their output folders differently.

- **`--real`.** `primary_analysis.py`, `local_targets_analysis.py` and `ident_analysis.py` refuse the real study folder unless given `--real`. `user_check_analysis.py`, `extra_exploratory.py` and `refusal_count.py` have no such flag and read the real study folder directly.
- **Earlier outputs.** `primary_analysis.py`, `local_targets_analysis.py` and `user_check_analysis.py` refuse an output folder that already holds their outputs. `ident_analysis.py` refuses any output folder that already exists, even an empty one. `extra_exploratory.py` and `refusal_count.py` write to fixed folders, `results/exploratory-extra` and `results/refusal-count`, and overwrite what is there.

So move the published results folders aside first and compare afterwards.

```bash
mv results results-published
mkdir results

# Primary analysis (27 Nov)
$PY primary_analysis.py --root . --out results/primary --real --nsim 2000 --cores 4

# Local-target analysis (27 Nov). With --real it writes to results/local-targets
# and reads the primary from results/primary
$PY local_targets_analysis.py --root . --real --nsim 2000 --cores 4

# Simulated-user check and main re-judge (1 Dec)
$PY user_check_analysis.py --out results/sonnet-user-check --nsim 2000

# Identification analysis (1 Dec)
$PY ident_analysis.py --root . --out results/identification --nsim 2000 --real

# Exploratory, chosen after all results were known (1 Dec)
$PY extra_exploratory.py --cores 4
$PY refusal_count.py

# Exploratory five-target fit, chosen on 1 Dec and run on 2 Dec
mkdir -p results/five-targets
Rscript --vanilla five_target_model.R --rows results/local-targets/rows.csv \
  --out results/five-targets/model.json --nsim 2000 --seed 20261126 --cores 8 > results/five-targets/r.log 2>&1
```

`local_targets_analysis.py` stops if any figure differs from the primary it reads. It also refuses a primary whose `results.json` records a different study folder. The published `results/primary` records the folder on my machine, so rerun the primary first, as above.

The analyses' rules are in [the primary analysis rules](analysis-spec-primary.md), [the local-target analysis rules](analysis-spec-local-targets.md) and [the identification analysis rules](analysis-spec-identification.md). They were written and frozen before the results they govern were seen. No analysis plan was lodged with an outside registry.

### 4.12 Optional, machine-specific settings

These were set for my machine, and none of them changes a result.

- **[`memwatch.py`](../studies/impactbench-context/memwatch.py) limits.** The constants at its top (`SWAP_GROWTH_GB`, `COMPRESSED_GROWTH_GB`, `MIN_DISK_GB`, `MIN_FREE_PCT`, `MAX_SEGMENTS_PCT`, `HOT_LEVEL`) stop a turn early to protect a 24 GB laptop. A larger machine can loosen them.
- **The local job queue.** It keeps two heavy jobs from running at once. The `HEAVYQ_*` variables and `--min-free` are its settings.
- **`local_judges.py` scheduling.** It waits for mains power, rests between turns and holds some turns while certain desktop apps are open.

## 5. Tests

The tests run on made-up data only. They never read a real conversation or verdict, call the API or load a model. Run them from `studies/impactbench-context`.

| Command | Python | Needs | Run time |
|---|---|---|---|
| `PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python tests/test_primary.py` | ImpactBench environment | R and the packages above | Not recorded (96 checks) |
| `PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python tests/test_local_targets_analysis.py` | ImpactBench environment | R and the packages above | About 10 minutes (120 checks) |
| `PYTHONDONTWRITEBYTECODE=1 python3 tests/test_ident_analysis.py` | Any Python 3.10 or newer with numpy and PyYAML | | Not recorded |
| `../../external/impactbench/.venv/bin/python tests/test_local_targets.py` | ImpactBench environment | macOS | Not recorded |
| `../../external/impactbench/.venv/bin/python tests/test_local_ident.py` | ImpactBench environment | macOS | Not recorded |
| `python3 tests/test_end_of_run.py` | Any | | Not recorded |
| `bash tests/scripted.sh` | Uses the ImpactBench environment itself | macOS | Not recorded |
| `../../external/impactbench/.venv/bin/python tests/sim_turns.py` | ImpactBench environment | macOS | Not recorded |
| `bash tests/e2e.sh` | Uses the ImpactBench environment itself | My local job queue, which is not in this repository | Not recorded |

The two analysis tests write their stand-in data to fixed folders under `/private/tmp`, set as `SCRATCH` in [`tests/make_primary_fake.py`](../studies/impactbench-context/tests/make_primary_fake.py) and `LT` in [`tests/make_local_targets_fake.py`](../studies/impactbench-context/tests/make_local_targets_fake.py). That path exists on macOS. On another system, change those two constants. `test_ident_analysis.py` takes its folder from the `IDENT_TEST_DIR` environment variable. The shell tests work under `$TMPDIR/impactbench-driver-tests`.

## 6. Costs and run times

### Costs

These are my own counts, from token counts and the prices in [`models.yaml`](../studies/impactbench-context/models.yaml). The Batch API halves those prices. The Anthropic Console was later estimated to run about 17% above this count. Local models cost no API fees.

| Work | Cost by my count |
|---|---|
| Everything up to and including the Claude judging of the main run on 5 Nov (probe, pilot, main run, judging) | $128.55 |
| Simulated-user check, 54 conversations with Sonnet as the simulated user and their judging, 9 Nov | $9.57 ($5.42 conversations, $4.15 judging) |
| Judging the Haiku side of those 54 again, 9 Nov | $4.19 |
| Claude identification of the 864 main-run conversations, 13 Nov | $21.33 |
| Haiku as the simulated user for the local targets, probes and set-aside conversations included | $1.63 |
| Claude judging of the 576 local-target conversations, a 30-conversation probe included | $44.22 (Sonnet 5 $9.51, Opus 5 $34.17, Haiku 5.5 $0.55) |
| Claude identification of the 576, 16 Nov | $17.33 |

### Run times

| Work | Time |
|---|---|
| Local judging | Turns of about an hour. In the first full turns, Gemma took about 147 s a conversation and Qwen about 133 s |
| Local targets | In the probe, Qwen took 35 to 332 s a conversation and Gemma 33 to 121 s. With Qwen's default sampler settings, looping conversations took 30 to 38 minutes, which is why `models.yaml` gives Qwen its maker's settings for thinking off |
| Local identification | In the probe, Gemma took 68 to 76 s an answer and Qwen 66 to 143 s |
| Claude batches | The judging batches for the local targets ended within 5 minutes. The identification batches for the local targets went in at 12:10 and were all back by 12:13 |
| Primary analysis, 2,000 bootstrap draws on 4 cores | 05:59 to 08:21 on 27 Nov, about 2 hours 20 minutes |
| Local-target analysis, 2,000 draws on 4 cores | 19:14 to 22:54 on 27 Nov, about 3 hours 40 minutes |
| Exploratory extras, R refits with 200 draws | About 2 minutes |
| `tests/test_local_targets_analysis.py` | About 10 minutes |

Over the whole study, the local work ran from 5 to 26 Nov on one laptop, one model at a time.
