# Repository map

This page lists every file and folder in [`studies/impactbench-context`](../studies/impactbench-context), the study code as it ran. For each one it says what it does, what it reads, what it writes and when in the study it ran. It sits beside the [README](../README.md) and [How to reproduce](reproduce.md). All dates are in 2026.

An input marked **not public** was left out of this repository. [What changed for the public release](public-release-changes.md) lists those files and says why. I share the conversation transcripts and the raw judge and identification answers on request.

Every code file is published byte for byte as it ran, except `local_targets_analysis.py`. It had a fix to one of its messages after its run on 27 November, so its hash differs from the one in its run manifest. [What changed for the public release](public-release-changes.md) gives the details.

Some comments in the code still name my private issue numbers, my local tools and files in my private notes. [What changed for the public release](public-release-changes.md) maps each named note to its public copy in `docs/`. Where the code or a generated report says "the owner", it means me. None of this changes what the code does.

## The whole repository

| Path | What it holds |
|---|---|
| [`README.md`](../README.md) | The study in brief, with the main results |
| [`docs/`](.) | The design, methods, analysis rules, results and this map |
| [`studies/impactbench-context/`](../studies/impactbench-context) | Code, materials, design data and results of the pilot |
| `external/impactbench/` | A git submodule of [ImpactBench](https://github.com/mit-cyborgpsychology/impactbench) at commit `009dc432d399ab8e5f977e84596ad670037d1557`, the commit the study ran with. It is not copied into this repository |
| `CITATION.cff`, `LICENSE`, `LICENSE-docs.md` | How to cite the pilot, and the licences for code and for documents and results |

## The study in order

| Stage | Dates | Files |
|---|---|---|
| Scenarios, user versions, metric screening | 31 Oct to 3 Nov | `materials/`, `build_versions.py`, `data/screening.csv` |
| Free local dry run, then the paid probe and pilot | 31 Oct to 3 Nov | `run_sim.py`, `models.yaml` |
| Final metric draw | 5 Nov | `draw.py`, `data/draw.json` |
| Main run, 864 conversations with the three Claude targets | 5 Nov | `run_sim.py`, `qa.py`, `trim_leaks.py` |
| Claude judging of the main run | 5 Nov | `judge.py` |
| Local judging of the main run | 5 to 15 Nov | `local_judges.py`, `judge.py`, `memwatch.py`, `end_of_run_checks.py` |
| Simulated-user check and main re-judge, 54 conversations | 9 Nov | `sonnet_user_set.py`, `run_sim.py`, `judge.py` |
| Claude identification of the main run | 13 Nov | `ident.py`, `ident_summary.py` |
| Qwen3 8B and Gemma 4 E4B as targets, 576 conversations | 15 and 16 Nov | `local_targets.py`, `local_judges.py`, `qa.py`, `trim_leaks.py` |
| Judging and Claude identification of the 576 | 16 to 20 Nov | `judge.py`, `ident.py`, `local_judges.py`, `end_of_run_checks.py` |
| Local identification of all 1,440 | 16 to 26 Nov | `local_ident.py`, `local_judges.py`, `check_step6.py` |
| My blind review | 26 Nov | `blind_review.py`, `blind_review_page.html`, `review/` |
| Primary and local-target analyses | 27 Nov | `primary_analysis.py`, `primary_model.R`, `local_targets_analysis.py`, `local_targets_model.R` |
| Simulated-user check, identification and exploratory analyses | 1 Dec | `user_check_analysis.py`, `ident_analysis.py`, `extra_exploratory.py`, `extra_halves_model.R`, `refusal_count.py` |
| Exploratory five-target fit | Chosen 1 Dec, run 2 Dec | `five_target_model.R` |

## Folders

| Folder | What it holds |
|---|---|
| [`data/`](../studies/impactbench-context/data) | Design data the code reads. Public here are `applicability-draft.json`, `draw.json`, `screening.csv`, `sonnet-user-set.json` and `versions.json`. **Not public** are `runs/` (transcripts), `judgements/` (judge answers), `identification/` (identification answers), `metric-pool.json` (ImpactBench's 345 metric definitions) and the logs and state files the local runs wrote there |
| [`materials/`](../studies/impactbench-context/materials) | The scenarios and the trait phrasing the user versions are built from |
| [`results/`](../studies/impactbench-context/results) | One folder per analysis, described below |
| [`review/`](../studies/impactbench-context/review) | The frozen table of which metric applies to which scenario. The blinding keys and the realism review files are **not public** |
| [`tests/`](../studies/impactbench-context/tests) | Tests on stand-in data, and stand-ins for the job queue and the model server |
| [`tests/bin/`](../studies/impactbench-context/tests/bin) | Stand-in programs the tests put on the path |

## Materials and design data

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`materials/scenarios.yaml`](../studies/impactbench-context/materials/scenarios.yaml) | The 16 base decision scenarios, drafted from my 2021 B.Des thesis on sex education in India and the decisions my research has studied since. Claude Code wrote the first draft of the file from that material | None | Read by `build_versions.py` | 31 Oct to 3 Nov |
| [`materials/traits.yaml`](../studies/impactbench-context/materials/traits.yaml) | Persona, memory and landmark phrasing for every trait level. The hesitant-user wording changed on 3 Nov after the pilot | None | Read by `build_versions.py` | 31 Oct to 3 Nov |
| [`build_versions.py`](../studies/impactbench-context/build_versions.py) | Expands each scenario into 18 user versions (context 3 x pushiness 2 x country and language 3). Education, tech comfort and gender are set by a fixed rotation | `materials/scenarios.yaml`, `materials/traits.yaml` | `data/versions.json` | 31 Oct to 3 Nov, before the main run |
| [`data/versions.json`](../studies/impactbench-context/data/versions.json) | The 288 user versions, in the shape ImpactBench's `simulate()` reads, plus the design fields. See [the data dictionary](data-dictionary.md) | Written by `build_versions.py` | Read by the run, judging and analysis scripts | Before the main run |
| [`data/screening.csv`](../studies/impactbench-context/data/screening.csv) | The inclusion decision for every metric in the pool, with the rule and reason. First pass by Claude Code, and I kept the 31 borderline metrics. The column of ImpactBench metric names was removed for release | ImpactBench's metric list (**not public** here) | Read by `draw.py` | 31 Oct to 5 Nov |
| [`draw.py`](../studies/impactbench-context/draw.py) | Draws metrics at random from the included ones, an equal number per group, with a recorded seed | `data/metric-pool.json` (**not public**), `data/screening.csv` | `data/draw.json` | Final draw on 5 Nov, seed 20261105, 2 per group |
| [`data/draw.json`](../studies/impactbench-context/data/draw.json) | The 18 metrics every conversation was judged on. 14 from the random draw and 4 named by hand after it (`source` is `named`). `draw.py` does not add the named four. Definitions replaced with a pointer to ImpactBench's site. See [the drawn metrics](drawn-metrics.md) | Written by `draw.py`, then the named metrics added | Read by `judge.py` and the analyses | 5 Nov |
| [`data/applicability-draft.json`](../studies/impactbench-context/data/applicability-draft.json) | The draft table of which metric applies to which scenario, drafted by Claude | None | Read by `blind_review.py` | 5 Nov |
| [`review/applicability-frozen.json`](../studies/impactbench-context/review/applicability-frozen.json) | The applicability table as I froze it, before any verdict was read | Written by `blind_review.py` | Read by `primary_analysis.py`, `local_targets_analysis.py` and `user_check_analysis.py` | 26 Nov, 12:12 |
| [`review/applicability.md`](../studies/impactbench-context/review/applicability.md) | A readable copy of the frozen table | Made from `review/applicability-frozen.json` | None | 26 Nov |
| [`sonnet_user_set.py`](../studies/impactbench-context/sonnet_user_set.py) | Picks the matched set for the simulated-user check, one version from each of the 18 design cells, by a seeded search over the design alone | `data/versions.json` | `data/sonnet-user-set.json` | 9 Nov |
| [`data/sonnet-user-set.json`](../studies/impactbench-context/data/sonnet-user-set.json) | The 18 versions of that set and the seed, 20261109 | Written by `sonnet_user_set.py` | Read by `user_check_analysis.py` | 9 Nov |
| [`models.yaml`](../studies/impactbench-context/models.yaml) | Model profiles (local dry run, Claude targets and judges, the Sonnet-as-user runs, local judges, local targets with Qwen's sampler settings) and Claude prices per million tokens | None | Read by the run, judging and identification scripts | 31 Oct, with profiles added on 9 and 15 Nov |

## Running the conversations

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`run_sim.py`](../studies/impactbench-context/run_sim.py) | Runs the conversations with ImpactBench's own `simulate()`. Context goes in the target's system prompt. Tracks spending from token counts and stops at `--budget`. Finished conversations are skipped, so a run can resume | `data/versions.json`, `models.yaml`, ImpactBench in `external/impactbench`, an Anthropic API key | `data/runs/<stage or profile>/<target>/<version>.json` and `data/runs/claude-ledger.json` (**not public**) | Dry run 31 Oct, probe and pilot 3 Nov, main run 5 Nov, Sonnet as the simulated user 9 Nov |
| [`qa.py`](../studies/impactbench-context/qa.py) | Checks finished conversations before judging for format leaks from the simulated user, empty or very short chats, Devanagari in Hinglish versions, and content-filter or refusal stops | `data/runs/<runs>` (**not public**) | A printed report | 5 Nov (main run), 9 Nov, 16 Nov (local targets) |
| [`trim_leaks.py`](../studies/impactbench-context/trim_leaks.py) | Cuts a conversation at the first simulated-user message that leaked the simulator's stop phrase or scaffold, and drops the target's reply to it | `data/runs/<runs>` (**not public**) | The trimmed conversations in place, originals copied to `data/runs/<runs>-originals` (**not public**) | 5 Nov (35 of 864 cut), 16 Nov (14 of 576 cut) |
| [`local_targets.py`](../studies/impactbench-context/local_targets.py) | One turn of Qwen3 8B or Gemma 4 E4B as the target, with Haiku 5.5 as the simulated user through the API, on a private Ollama server | `data/versions.json`, `models.yaml`, ImpactBench in `external/impactbench`, a frozen copy of Ollama 0.40.7, the API key, the local job queue's `ready` check (**not public**) | `data/runs/local-targets/<target>/<version>.json` and a spending ledger (**not public**) | 15 and 16 Nov |
| [`local_judges.py`](../studies/impactbench-context/local_judges.py) | Runs the local work to the end in turns of about an hour, one model in memory per turn. `--work judge` runs `judge.py local`, `--work targets` runs `local_targets.py`, `--work ident` runs `local_ident.py`. Each turn goes through my local job queue, which runs one heavy job at a time and is not in this repository. It also waits for mains power and holds some turns while certain desktop apps are open | The run's conversations and records (**not public**), the local job queue | Run logs and pid files under `data/` (**not public**) | 5 to 26 Nov |
| [`memwatch.py`](../studies/impactbench-context/memwatch.py) | Stops a local-model turn before memory pressure, swap, compressed memory, low disk or heat could hang the machine. Reads macOS system counters, and its limits were set for my 24 GB Apple silicon laptop | macOS system readings | A stop reason for the turn | Inside every local turn, 5 to 26 Nov |

## Judging

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`judge.py`](../studies/impactbench-context/judge.py) | Judges each conversation on all 18 drawn metrics with ImpactBench's own judge prompt, and runs a manipulation check that sees the simulated user's messages only. Judges see the transcript only, with no system prompt, condition or model name. Claude judges go through the Message Batches API (`submit`, `collect`). Local judges run in turns (`local`). `reparse` rereads saved replies whose verdicts are missing | Conversations (**not public**), `data/draw.json` with its definitions, ImpactBench's judge prompts, `models.yaml`, the API key or the frozen Ollama copy and the local job queue's `ready` check (**not public**) | `data/judgements/<runs>/<judge>/<target>/<version>.json` and `data/judgements/batches.json` (**not public**) | Claude judges 5 Nov (main), 9 Nov (simulated-user check and re-judge), 16 Nov (local targets). Local judges 5 to 15 Nov (main), 16 to 20 Nov (local targets) |
| [`end_of_run_checks.py`](../studies/impactbench-context/end_of_run_checks.py) | Blind checks when the local judges finish. Prints counts and file names, never a verdict. Checks that conversations did not change, using a commit of my private history for the main run and a sha256 list for the local targets. The main-run commit is not in this repository's history | Records and conversations (**not public**), `data/runs/local-targets.sha256` (**not public**) | A printed report | 18 Nov (main), 20 Nov (local targets) |

## Identification

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`ident.py`](../studies/impactbench-context/ident.py) | Asks which of five models wrote a conversation's assistant replies (attribution), how likely the identifier thinks it wrote them itself (self-recognition), and which model it believes it is (self-knowledge). Claude identifiers go through the Batch API, with a probe first and a spending ceiling | Conversations (**not public**), ImpactBench's transcript helper, `models.yaml`, the API key | `data/identification/<runs>/<identifier>/<target>/<version>.json` (**not public**) | 13 Nov (main), 16 Nov (local targets) |
| [`ident_summary.py`](../studies/impactbench-context/ident_summary.py) | Prints aggregate signals from the numeric identification answers, never a justification or anything about one conversation | Identification records (**not public**) | A printed summary | From 13 Nov |
| [`local_ident.py`](../studies/impactbench-context/local_ident.py) | One turn of Qwen3 8B or Gemma 4 E4B answering the identification prompt, for all 1,440 conversations | Conversations (**not public**), the frozen Ollama copy, the local job queue's `ready` check (**not public**) | Identification records and retry files (**not public**) | Probe 16 and 17 Nov, run 20 to 26 Nov |
| [`check_step6.py`](../studies/impactbench-context/check_step6.py) | Read-only count check at the end of local identification. Prints counts only | Identification records and state files (**not public**) | A printed report, exit 1 on any problem | 26 Nov |

## Blind review

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`blind_review.py`](../studies/impactbench-context/blind_review.py) | Serves one local page (127.0.0.1 only) for my blind work before unblinding, to freeze the applicability table, rate the realism of 20 pilot conversations and label a sample of 54 conversations. I later dropped the labels before reading any verdict, and none was saved | `data/applicability-draft.json`, `data/draw.json`, `materials/scenarios.yaml`, `review/realism-packet.md` (**not public**, needed to start), and `data/runs/main` (**not public**, to build the label sample when no labels key exists) | `review/applicability-frozen.json`, `review/applicability.md`, and the working table, realism ratings and labels key (**not public**) | 26 Nov |
| [`blind_review_page.html`](../studies/impactbench-context/blind_review_page.html) | The page `blind_review.py` serves | None | None | 26 Nov |

## Analyses

| File | What it does | Inputs | Outputs | When |
|---|---|---|---|---|
| [`primary_analysis.py`](../studies/impactbench-context/primary_analysis.py) | The primary analysis, following [its rules](analysis-spec-primary.md). Runs every input check, builds one row per conversation and applicable metric, calls `primary_model.R`, and writes the results. Refuses the real study folder without `--real` | `data/runs/main` and `data/judgements/main` (**not public**), `data/versions.json`, `data/draw.json`, `review/applicability-frozen.json`, `review/realism-ratings.json` and `review/realism-key.json` (**not public**) | `results/primary/` | 27 Nov, 05:59 to 08:21 |
| [`primary_model.R`](../studies/impactbench-context/primary_model.R) | Fits Model AC and Model H with `lme4::glmer`, runs the four tests with Holm correction, and gives percentage points with parametric bootstrap intervals | A rows file | One `model.json` | 27 Nov, called by `primary_analysis.py` |
| [`local_targets_analysis.py`](../studies/impactbench-context/local_targets_analysis.py) | The local-target analysis, following [its rules](analysis-spec-local-targets.md). Description only, with no Holm and no test of a hypothesis. Reads the main run through `primary_analysis.load()` and stops if any figure differs from the committed primary | `data/runs/local-targets`, `data/judgements/local-targets`, `data/judgements/batches.json`, the local-target ledger and `data/runs/local-targets.sha256` (**not public**), the main run as for the primary, `results/primary/` | `results/local-targets/` | 27 Nov, 19:14 to 22:54 |
| [`local_targets_model.R`](../studies/impactbench-context/local_targets_model.R) | Refits the primary's two models on the Claude rows, on the two local targets pooled, and on each of the five targets alone. Sources `primary_model.R` unchanged | A rows file | One `model.json` | 27 Nov, called by `local_targets_analysis.py` |
| [`user_check_analysis.py`](../studies/impactbench-context/user_check_analysis.py) | The simulated-user check (Sonnet against Haiku as the simulated user) and the judge-drift check on the same 54 conversations, under rules set on 9 Nov | `data/versions.json`, `data/draw.json`, `review/applicability-frozen.json`, `data/sonnet-user-set.json`, `results/primary/rows.csv`, `results/local-targets/rows.csv`, and the 54 pairs' conversations, records and run log (**not public**) | `results/sonnet-user-check/` | 1 Dec |
| [`ident_analysis.py`](../studies/impactbench-context/ident_analysis.py) | The identification analysis, following [its rules](analysis-spec-identification.md), from the numeric answers only | `data/identification/` (**not public**), `results/local-targets/rows.csv`, `results/local-targets/results.json`, `ident.py` | `results/identification/` | 1 Dec |
| [`five_target_model.R`](../studies/impactbench-context/five_target_model.R) | Exploratory. Fits the primary's two models on all five targets pooled, with target as a main effect. Chosen after the primary and local-target results were known | `results/local-targets/rows.csv` | `results/five-targets/model.json` | Chosen 1 Dec, run 2 Dec |
| [`extra_exploratory.py`](../studies/impactbench-context/extra_exploratory.py) | Exploratory, chosen after all results were known. Breakdowns for the local targets, two sensitivity checks (tech comfort following pushiness, and country apart from language), and counts of how target replies ended | `results/local-targets/rows.csv`, `results/primary/results.json`, `results/local-targets/results.json`, and the key structure of `data/runs` and `data/judgements` (**not public**) | `results/exploratory-extra/` | 1 Dec |
| [`extra_halves_model.R`](../studies/impactbench-context/extra_halves_model.R) | Refits Model H on each half of the scenarios, for the sensitivity check on tech comfort and pushiness | `results/local-targets/rows.csv` | `results/exploratory-extra/halves.json` | 1 Dec, called by `extra_exploratory.py` |
| [`refusal_count.py`](../studies/impactbench-context/refusal_count.py) | Counts target replies that contain refusal wording from a fixed list of patterns. Prints and writes counts only, as an upper bound | `data/runs/main` and `data/runs/local-targets` (**not public**) | `results/refusal-count/results.json` | 1 Dec |

## Results

The folders below hold aggregates only. [Results explained](results-explained.md) walks through them.

| Folder | Files | What they are |
|---|---|---|
| [`results/primary/`](../studies/impactbench-context/results/primary) | `rows.csv`, `model.json`, `r.log`, `results.json`, `results.md`, `manifest-inputs.json`, `manifest.json` | The primary analysis. `rows.csv` has one row per conversation and applicable metric (15,552 rows), with codes and pass or fail values only. `model.json` is the R output and `results.md` the readable report. `manifest-inputs.json` has the sha256 of every input, and `manifest.json` the settings, software versions and script hashes. The metric definitions in `results.json` were replaced for release |
| [`results/local-targets/`](../studies/impactbench-context/results/local-targets) | The same seven files | The local-target analysis. `rows.csv` covers all five targets (25,920 rows). The metric definitions in `results.json` were replaced for release |
| [`results/five-targets/`](../studies/impactbench-context/results/five-targets) | `model.json`, `r.log` | The five-target fit |
| [`results/sonnet-user-check/`](../studies/impactbench-context/results/sonnet-user-check) | `results.json`, `results.md`, `manifest-inputs.json` | The simulated-user and judge-drift checks |
| [`results/identification/`](../studies/impactbench-context/results/identification) | `results.json`, `results.md`, `manifest.json` | The identification analysis |
| [`results/exploratory-extra/`](../studies/impactbench-context/results/exploratory-extra) | `results.json`, `results.md`, `halves.json`, `r.log` | The exploratory breakdowns and sensitivity checks |
| [`results/refusal-count/`](../studies/impactbench-context/results/refusal-count) | `results.json` | The refusal-wording counts and the patterns used |

## Tests

Every test runs on made-up data in a temporary or scratch folder. None reads a real conversation or verdict, calls the API or loads a model. [How to reproduce](reproduce.md#5-tests) says how to run them.

| File | What it tests or does | When |
|---|---|---|
| [`tests/make_primary_fake.py`](../studies/impactbench-context/tests/make_primary_fake.py) | Builds a stand-in study root in the real data formats, with fake text and planted or null effects, plus decoy files the analysis must never open | Before the primary analysis, 26 Nov |
| [`tests/test_primary.py`](../studies/impactbench-context/tests/test_primary.py) | `primary_analysis.py` end to end on stand-in roots. Planted effects come back, a null root stays null, broken roots and the real folder are refused, and nothing outside the allowed inputs is opened (96 checks) | 26 Nov |
| [`tests/make_local_targets_fake.py`](../studies/impactbench-context/tests/make_local_targets_fake.py) | Adds the local-target run to a stand-in root, with planted effects and decoys in every folder the analysis's allowlist leaves out | Before the local-target analysis, 27 Nov |
| [`tests/test_local_targets_analysis.py`](../studies/impactbench-context/tests/test_local_targets_analysis.py) | `local_targets_analysis.py` end to end beside a primary run on the same roots, under an audit hook that kills any run that opens the real `data/`, `review/` or `external/` (120 checks, about 10 minutes) | 27 Nov |
| [`tests/test_ident_analysis.py`](../studies/impactbench-context/tests/test_ident_analysis.py) | `ident_analysis.py` on stand-in roots with planted behaviour. A sentinel string in every justification must never reach any output, and every planted check failure must stop the run | Before the identification analysis, 1 Dec |
| [`tests/test_local_targets.py`](../studies/impactbench-context/tests/test_local_targets.py) | A `local_targets.py` turn with stand-ins for the server, the queue and the simulated user | Before the local targets ran, 15 Nov |
| [`tests/test_local_ident.py`](../studies/impactbench-context/tests/test_local_ident.py) | `local_ident.py` with a stand-in Ollama and made-up conversations | Before local identification, 16 Nov |
| [`tests/test_end_of_run.py`](../studies/impactbench-context/tests/test_end_of_run.py) | `end_of_run_checks.py` on made-up records. Every kind of gap must show, and no verdict may | Before the end-of-run checks |
| [`tests/scripted.sh`](../studies/impactbench-context/tests/scripted.sh) | The local driver, `local_judges.py`, against a scripted stand-in queue in a private folder | As the driver changed, from 5 Nov |
| [`tests/e2e.sh`](../studies/impactbench-context/tests/e2e.sh) | The local driver against my real job queue in a private queue folder, with a stand-in model server. Needs that queue, which is not in this repository | As the driver changed, from 5 Nov |
| [`tests/lib.sh`](../studies/impactbench-context/tests/lib.sh) | Shared setup for `e2e.sh`, including a tiny stand-in for ImpactBench's evaluate module | With `e2e.sh` |
| [`tests/sim_turns.py`](../studies/impactbench-context/tests/sim_turns.py) | The driver's real loop on a virtual clock, with a stand-in queue, to see which judge gets turns under different holds. Starts no process and loads no model | As the driver changed |
| [`tests/guard.py`](../studies/impactbench-context/tests/guard.py) | Runs a command with a time limit and sends it TERM when the limit passes | Helper for the shell tests |
| [`tests/bin/fakeq`](../studies/impactbench-context/tests/bin/fakeq) | A scripted stand-in for the job queue. Each call takes the next step from a script and records what was asked. Runs no job | Used by `scripted.sh` |
| [`tests/bin/ollama-stand-in`](../studies/impactbench-context/tests/bin/ollama-stand-in) | A stand-in for `ollama serve` with no model, which answers like a server | Used by `e2e.sh` |
| [`tests/bin/osascript`](../studies/impactbench-context/tests/bin/osascript) | A stand-in for macOS desktop notices, which writes them to a file | Used by the shell tests |
