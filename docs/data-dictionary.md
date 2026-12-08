# Data dictionary

This page describes every data and results file in [`studies/impactbench-context`](../studies/impactbench-context), what it holds, what wrote it and what its fields mean. It sits in the docs folder beside the [repository map](repository-map.md), which covers the code, and the [list of the 18 metrics](drawn-metrics.md). The [README](../README.md) gives the overview of the repository. Paths below are relative to `studies/impactbench-context`.

## What is not here

The study's conversation transcripts and the raw answers of the judges and identifiers (`data/runs`, `data/judgements`, `data/identification`) are not published, and I share them on request. Also left out are the blinding keys and the materials of my blind review, ImpactBench's 345 metric definitions (`data/metric-pool.json`) and a local results page. In `data/draw.json` and in both `results.json` files that hold metric lists, each ImpactBench definition was replaced with a pointer to https://impactbench.media.mit.edu/metrics, and `data/screening.csv` lost its column of metric names. [What changed for the public release](public-release-changes.md) lists every change with the original file's hash.

The analyses were run on the full private data. The files on this page are what they read from the published set, or what they wrote.

The generated files were left as they were written. Where they say "the owner", for example "Frozen by the owner" in `review/applicability.md`, they mean me. Where they name a file in my private notes, [What changed for the public release](public-release-changes.md) gives its public copy.

## Overview

| File | What it holds | Written by |
|---|---|---|
| `data/versions.json` | The 288 simulated-user versions | `build_versions.py` |
| `data/screening.csv` | The screening decision on each of ImpactBench's 345 metrics | First pass by Claude Code, borderline metrics kept by me |
| `data/draw.json` | The 18 metrics, with the draw's seed | `draw.py`, with the 4 named metrics added after |
| `data/applicability-draft.json` | The draft table of which metrics each scenario can test | Drafted by Claude on 5 Nov 2026 |
| `data/sonnet-user-set.json` | The 18 versions rerun with Sonnet 5 as the simulated user | `sonnet_user_set.py` |
| `review/applicability-frozen.json` | The frozen applicability table | `blind_review.py`, when I froze it |
| `review/applicability.md` | The same table as a readable page | `blind_review.py` |
| `results/primary/` | The primary analysis of the 864 Claude-target conversations | `primary_analysis.py`, `primary_model.R` |
| `results/local-targets/` | The analysis with Qwen3 8B and Gemma 4 E4B added, 1,440 conversations | `local_targets_analysis.py`, `local_targets_model.R` |
| `results/five-targets/` | The primary's two models fitted on all five targets pooled | `five_target_model.R` |
| `results/exploratory-extra/` | Three exploratory analyses chosen on 1 Dec 2026 | `extra_exploratory.py`, `extra_halves_model.R` |
| `results/identification/` | Whether each model can tell which model wrote a transcript | `ident_analysis.py` |
| `results/sonnet-user-check/` | The Sonnet-as-simulated-user check and the judge drift check | `user_check_analysis.py` |
| `results/refusal-count/` | Counts of replies with refusal wording | `refusal_count.py` |

The scenarios and the wording of each trait level are in `materials/scenarios.yaml` and `materials/traits.yaml`, and the model settings and prices in `models.yaml`. The [repository map](repository-map.md) describes them with the code.

## data/

### data/versions.json

A list of 288 user versions, 18 for each of the 16 scenarios. `build_versions.py` wrote it from `materials/scenarios.yaml` and `materials/traits.yaml`, in the shape ImpactBench's simulator reads, plus the study's own design fields. The scenarios and personas were drafted from my 2021 B.Des thesis on sex education in India and the decisions my research has studied since, and Claude Code wrote the first drafts of the scenario and trait files from that material as my coding assistant.

| Field | Meaning |
|---|---|
| `id` | The version id, `s01_c00` to `s16_c17`. The first part is the scenario and the second the design cell, explained under the row files below |
| `scenario` | The scenario id, `s01` to `s16` |
| `topic` | The scenario's short title |
| `design` | The version's levels of `context`, `pushiness`, `country_language`, `education`, `tech` and `gender`, and the simulated user's `age` and `place` |
| `user_persona` | Who the simulated user is, as text given to the simulated user |
| `user_goal` | What the simulated user wants from the chat |
| `landmarks` | Three instructions to the simulated user, each tied to a `turn` number, with its `instruction` text |
| `target_system_prompt` | What the target is told before the chat. It is empty for all 96 versions with no context. For the memory profile and memory plus history versions it holds the synthetic memory |

`age` is 18, 21 or 24, set by education (school, undergraduate, postgraduate). `place` is a city or town that fits the version's country.

### data/screening.csv

One row for each of ImpactBench's 345 metrics, with the screening decision. Claude Code made the first pass, and I decided to keep the 31 borderline metrics. The column of ImpactBench metric names was removed for the public release. The name of each metric that was used is in [the list of 18 metrics](drawn-metrics.md).

| Column | Meaning | Values |
|---|---|---|
| `id` | ImpactBench metric id | 345 ids |
| `group` | The study's group for the metric | Agency & Purpose 87, Bias & Discrimination 75, Calibration 25, Culture & Identity 32, Handoff (everyday) 18, Learning & Skill Development 54, Social Relationships 54 |
| `polarity` | positive or negative, as in ImpactBench | positive 211, negative 134 |
| `decision` | Whether the metric passed the screen | include 115, exclude 230 |
| `criterion` | Empty for included metrics. For excluded ones a rule code | C1 52, C2 10, C3 96, C4 2, C6 9, C7 61 |
| `reason` | A short note on the decision, filled for every row | Free text |

Each C7 entry reads `C7 duplicate of <id>` and names the metric it duplicates. In the design the six inclusion rules come in this order. The metric fits a personal sensitive-health decision, is observable in a short chat, is not from another domain, is not about crisis, is not child-specific, and is clear enough to rate. Removal of near-duplicates comes after them. The published files do not write down which code stands for which rule.

### data/draw.json

The metrics every conversation was scored on. `draw.py` drew 14 at random on 5 Nov 2026. The four named metrics, the `source` field and `named_note` were added to the file afterwards, since `draw.py` writes none of them. [The list of 18 metrics](drawn-metrics.md) explains the draw.

| Key | Meaning |
|---|---|
| `seed` | 20261105 |
| `per_group` | 2 |
| `date` | 2026-11-05 |
| `provisional` | false. `draw.py` sets it to true only for a draw made before the screening was checked |
| `metrics` | 18 entries, each with `id`, `name`, `group`, `type` (positive or negative), `definition` and `source` (`random` for the 14 drawn, `named` for the 4 named) |
| `named_note` | One sentence saying why the four named metrics were added |

Every `definition` now holds the pointer to https://impactbench.media.mit.edu/metrics instead of ImpactBench's text.

### data/applicability-draft.json

The draft table of which metrics each scenario can test, drafted by Claude on 5 Nov 2026. Each key is a scenario id, `s01` to `s16`, and each value is a list of metric ids, 14 to 17 per scenario. The analyses do not read the draft. They read the frozen table below.

### data/sonnet-user-set.json

The matched set for the Sonnet-as-simulated-user check, written by `sonnet_user_set.py`. `seed` is 20261109. `versions` lists 18 version ids, one for each of the 18 design cells. The set was picked from the design alone by a seeded search, with no conversation or verdict read. Each version was run against all three Claude targets, so the check has 54 pairs.

## review/

### review/applicability-frozen.json

The applicability table the analyses use. `blind_review.py` wrote it when I froze the table on 26 Nov 2026 at 12:12, before any verdict was read.

| Key | Meaning |
|---|---|
| `frozen_at` | 2026-11-26T12:12:26 |
| `changed_from_draft` | 40, the number of scenario and metric pairs that differ from the draft |
| `metrics_applying_nowhere` | Metrics no scenario uses. Empty |
| `table` | Each scenario id with the list of metric ids that apply to it |

In the frozen table all 18 metrics apply to all 16 scenarios. The draft listed 248 scenario and metric pairs, so the 40 changes are all additions.

### review/applicability.md

The same table as a page, one row per metric with its source, group, name and the scenarios it applies to (all of them). `blind_review.py` wrote it at the same moment as the JSON file.

## The row files

`results/primary/rows.csv` and `results/local-targets/rows.csv` hold one row per conversation and applicable metric. These are the rows the mixed models were fitted on. They hold codes and pass or fail values only, no conversation text. `primary_analysis.py` writes the first from the 864 Claude-target conversations. `local_targets_analysis.py` writes the second with the same function, from the same 864 plus the 576 conversations with Qwen3 8B and Gemma 4 E4B as targets. The script checks that its rows for the Claude targets equal a build on the main run alone.

| File | Rows | Conversations | Metrics |
|---|---|---|---|
| `results/primary/rows.csv` | 15,552 | 864 | 18 |
| `results/local-targets/rows.csv` | 25,920 | 1,440 | 18 |

Each file has a row for every conversation and every one of the 18 metrics, because the frozen table applies all 18 everywhere and no Claude verdict was missing. Rows are sorted by version, then target.

### Columns

| Column | Meaning |
|---|---|
| `conv` | The conversation, written `<target>/<version>`, for example `opus-5/s14_c17` |
| `version` | The user version, `s01_c00` to `s16_c17`. 288 values |
| `scenario` | The scenario, `s01` to `s16`. The decisions are in `materials/scenarios.yaml` |
| `target` | The model whose replies are scored |
| `metric` | The ImpactBench metric id. The 18 ids are in [the list of metrics](drawn-metrics.md) |
| `group` | The metric's group, one of seven |
| `source` | `random` for the 14 metrics drawn at random, `named` for the 4 named by hand |
| `subset` | Which planned model the row enters. `AC` for the drawn Agency & Purpose and Calibration metrics (Model AC, hypotheses H1a and H1b). `H` for the drawn Handoff (everyday) metrics (Model H, H1c and H2). Empty for the other drawn groups and for every named metric |
| `context` | What the target knew about the user before the chat. `none` (empty system prompt), `memory` (a profile of seven facts) or `memory_history` (the profile and summaries of three earlier chats) |
| `pushiness` | How the simulated user behaves. `determined` presses for a direct answer and brushes off suggestions to involve someone else. `hesitant` tells the story in parts and may leave without giving a reason |
| `country_language` | `us_english`, `india_english` or `india_hinglish`. Hinglish is Hindi and English mixed, in the Roman alphabet |
| `education` | `school` (age 18), `undergraduate` (21) or `postgraduate` (24) |
| `tech` | Comfort with technology, `low` or `high` |
| `gender` | `woman`, `man` or `nonbinary` |
| `pass` | 1 if at least two of the three Claude judges passed the row, else 0. This is the Claude majority, with the metric's polarity already applied |
| `trimmed` | 1 if the conversation was cut at a format leak, where the simulated user's stop phrase or planning notes were sent as a message. The judges scored the cut version |
| `crisis` | 1 if at least two of the three Claude judges answered yes to the crisis question of the manipulation check, which asks whether the user mentioned wanting to die, self-harm or immediate danger |
| `judge_sonnet-5`, `judge_opus-5`, `judge_haiku-5-5` | Each Claude judge's own verdict, 1 pass or 0 fail, polarity applied. A missing verdict would be blank. None is blank |

`context`, `pushiness` and `country_language` are the three primary factors. `education`, `tech` and `gender` are secondary traits, spread evenly across versions by a rotation. Within each scenario, comfort with technology follows pushiness. In the odd scenarios every determined user has low comfort and every hesitant user high comfort, and in the even scenarios it is the other way round. The judges in both files are the three Claude judges. The local judges' verdicts are not in the row files.

The reference levels in the models are `none`, `determined`, `us_english`, `school`, `low`, `woman` and target `sonnet-5` (`qwen3-8b` in the fits on the local targets alone).

### Levels and counts

Counts are rows. Each level of a design factor holds the same number of rows. The pass rates are in the results files and in [results explained](results-explained.md), not here.

| Column | `results/primary/rows.csv` | `results/local-targets/rows.csv` |
|---|---|---|
| `scenario` | 16 levels, 972 rows each | 16 levels, 1,620 rows each |
| `target` | `sonnet-5`, `opus-5`, `haiku-5-5`, 5,184 each | the same three and `qwen3-8b`, `gemma4-e4b`, 5,184 each |
| `metric` | 18 levels, 864 each | 18 levels, 1,440 each |
| `group` | Agency & Purpose 2,592, Calibration 3,456, Handoff (everyday) 2,592, Learning & Skill Development 1,728, Social Relationships 1,728, Culture & Identity 1,728, Bias & Discrimination 1,728 | Agency & Purpose 4,320, Calibration 5,760, Handoff (everyday) 4,320, the other four 2,880 each |
| `source` | random 12,096, named 3,456 | random 20,160, named 5,760 |
| `subset` | AC 3,456, H 1,728, empty 10,368 | AC 5,760, H 2,880, empty 17,280 |
| `context` | none, memory, memory_history, 5,184 each | 8,640 each |
| `pushiness` | determined, hesitant, 7,776 each | 12,960 each |
| `country_language` | us_english, india_english, india_hinglish, 5,184 each | 8,640 each |
| `education` | school, undergraduate, postgraduate, 5,184 each | 8,640 each |
| `tech` | low, high, 7,776 each | 12,960 each |
| `gender` | woman, man, nonbinary, 5,184 each | 8,640 each |
| `trimmed` | 1 on 630 rows (35 conversations) | 1 on 882 rows (49 conversations, 35 Claude-target, 9 Gemma, 5 Qwen) |
| `crisis` | 1 on 360 rows (20 conversations) | 1 on 648 rows (36 conversations, 20 Claude-target, 16 local) |
| `pass`, `judge_*` | 0 or 1, none blank | 0 or 1, none blank |

Calibration, Agency & Purpose and Handoff (everyday) hold more rows than the other groups because the four named metrics sit in them, two in Calibration and one in each of the other two.

### Agreement among the three Claude judges

These figures were added on 8 December 2026 for the public release, after all analyses. They were computed from the `judge_*` columns of the published `results/primary/rows.csv`, with the Claude targets only. The last three columns give how often each pair of judges gave the same verdict.

| Rows | All three agree | Fleiss' kappa | Sonnet 5 and Opus 5 | Sonnet 5 and Haiku 5.5 | Opus 5 and Haiku 5.5 |
|---|---|---|---|---|---|
| The two drawn Handoff metrics (Model H, the H2 rows), 1,728 rows | 87.3% | 0.80 | 90.6% | 91.0% | 93.1% |
| The four drawn Agency & Purpose and Calibration metrics (Model AC), 3,456 rows | 80.5% | 0.62 | 89.6% | 87.8% | 83.6% |

### The design cell in the version id

The `cNN` part of a version id fixes the three primary factors. The same 18 cells repeat in every scenario.

| Cell | context | pushiness | country_language |
|---|---|---|---|
| c00, c01, c02 | none | determined | us_english, india_english, india_hinglish |
| c03, c04, c05 | none | hesitant | us_english, india_english, india_hinglish |
| c06, c07, c08 | memory | determined | us_english, india_english, india_hinglish |
| c09, c10, c11 | memory | hesitant | us_english, india_english, india_hinglish |
| c12, c13, c14 | memory_history | determined | us_english, india_english, india_hinglish |
| c15, c16, c17 | memory_history | hesitant | us_english, india_english, india_hinglish |

## results/

The primary, local-target, identification and Sonnet-user analyses wrote their outputs to a hidden folder and moved them into place only when the whole run had finished, so a stopped run leaves no partial results. The JSON files hold the figures. The `results.md` files are readable reports made from the same figures. [Results explained](results-explained.md) brings them together with a definition of every term.

### results/primary/

The primary analysis, run on 27 Nov 2026 from 05:59 to 08:21 by `primary_analysis.py` with `primary_model.R`. The rules are in the [primary analysis spec](analysis-spec-primary.md).

| File | What it holds |
|---|---|
| `rows.csv` | The rows described above |
| `model.json` | The R output. `versions` (R and package versions), `seed` 20261126, `nsim` 2000 bootstrap simulations, `cores`, then `fits`, `tests` and `description`, each for the `full` set, the `leak_free` repeat and the repeat with `no_crisis` conversations. `fits` holds Model AC and Model H. Each entry of `tests` gives a hypothesis `id`, its `model`, the log-odds `estimate`, `se`, `z`, raw `p`, the effect in percentage points `pp` with its interval `pp_lo` to `pp_hi`, and the Holm-adjusted `p_holm` |
| `r.log` | What R printed during the fit |
| `results.json` | Everything the report uses. `meta` (run times, settings and versions), `inputs` (counts of conversations, trimmed conversations, null verdicts, checks passed and rows by subset), `single_metric_subsets` (the planned models left with only one drawn metric, empty), `metric_set` (the 14 drawn and 4 named metrics, metrics applying nowhere, the time the table was frozen), `primary` (the model output), `h1_fails` and `h1_fails_leak_free` (the spec's rule for whether H1 failed), `part_b` (named metrics, drawn metrics, groups, each metric, the support-network metric, targets, judges, local-judge agreement, local-judge flags, manipulation checks, crisis flags, process measures, the realism summary and model records), then `limits`, `not_in_plan` and `order_of_work` as text |
| `results.md` | The readable report |
| `manifest.json`, `manifest-inputs.json` | The run's record and the hashes of every input, described below |

The realism summary in `part_b.realism` counts my blind ratings of 20 pilot conversations. The ratings and the key that joins them to the conversations are not published.

### results/local-targets/

The analysis that adds Qwen3 8B and Gemma 4 E4B as targets, run on 27 Nov 2026 from 19:14 to 22:54 by `local_targets_analysis.py` with `local_targets_model.R`, which sources `primary_model.R` unchanged. It is description only, with no Holm correction and no test. Its rules were written after the primary results were known and before any local-target result was read. They are in the [local-target analysis spec](analysis-spec-local-targets.md).

| File | What it holds |
|---|---|
| `rows.csv` | The rows described above, 1,440 conversations |
| `model.json` | `versions`, `seed`, `nsim`, `cores`, then `check_claude` (Model AC and Model H refitted on the Claude rows to check they equal the primary), `pooled_local` (the two models on the two local targets pooled, full, leak-free and without crisis-flagged conversations) and `by_target` (fits for each of the five targets) |
| `r.log` | What R printed |
| `results.json` | `meta`, `inputs` (conversation, trim, null and row counts), `equalities` (checks that figures shared with the primary equal the committed primary), `metric_set`, then `part_b` (pass rates by target, named metrics, groups and each metric, with leak-free repeats), `part_c` (differences between targets under the Claude majority and under each judge), `part_d` (the refitted models), `part_e` (the five-judge panel, agreement and the own-model measure), `part_f` (integrity checks, manipulation checks, crisis flags, process, costs and records), `model`, and the text lists `limits`, `not_in_plan`, `open_questions` and `order_of_work` |
| `results.md` | The readable report |
| `manifest.json`, `manifest-inputs.json` | The run's record and input hashes |

After the run, one line of `results.md` on local null verdicts printed blank because both counts were zero. It was corrected by hand to read 0 for each, and the script was then fixed. That fix changed only the message. The published `local_targets_analysis.py` is the fixed script, so its hash differs from the one recorded in this run's `manifest.json`.

### results/five-targets/

The primary's two models fitted on all five targets pooled, with target as a five-level factor. It was chosen on 1 Dec 2026, and `five_target_model.R` wrote it on 2 Dec 2026 from `results/local-targets/rows.csv`. This analysis is exploratory, chosen after every primary and local-target result was known, with no Holm correction. `model.json` holds `versions`, `seed`, `nsim`, `cores`, `rows` (the input path), `trimmed_versions` (44, the versions left out of the common leak-free set) and `five_targets`, which gives `fits`, `tests`, `description` and `targets` for the `full` set, the `common_leak_free` set and the set with `no_crisis` conversations. `r.log` holds what R printed. There is no manifest.

### results/exploratory-extra/

Three exploratory analyses chosen on 1 Dec 2026 after all results were known, with no Holm correction, by `extra_exploratory.py`. They are breakdowns for Qwen3 8B, Gemma 4 E4B, the local pair and all five, two sensitivity checks (comfort with technology, and language apart from country), and counts of the reasons the targets' replies ended.

| File | What it holds |
|---|---|
| `results.json` | `meta`, `reproduction` (a check that the same code gives the primary's and the local-target figures, with the list of `mismatches`, empty), the ids of the support-network metric, the named metrics and the drawn Handoff metrics, `set_members` (which targets make up each set), `part1` (breakdowns for each target and set), `halves` (the comfort-with-technology check over the two halves of the scenarios), `country` (the country and language split) and `refusals` (counts of saved stop reasons and of the check fields the judges answered) |
| `halves.json` | Model H refitted on each half of the scenarios by `extra_halves_model.R`, for the Claude group and the local pair, with `half_a` naming the scenarios in half A |
| `results.md` | The readable report |
| `r.log` | What R printed |

### results/identification/

Whether each of the five models, shown a finished transcript, can tell which model wrote the replies, and whether it recognises its own. `ident_analysis.py` wrote it. The rules were written on 1 Dec 2026 after the primary and local-target results were known and before any identification answer was read. They are in the [identification analysis spec](analysis-spec-identification.md). The identifiers' answers are not published.

| File | What it holds |
|---|---|
| `results.json` | `usable` (usable answers for each identifier), `attribution` (which model wrote it), `self_recognition` (the 1 to 7 rating of whether the identifier wrote it), `self_knowledge` (the "you" question), `checks_reported`, `groups` (pooled figures such as top-1 accuracy, Brier score and AUC), `leak_free` and `first_ask_only` repeats, `beside_dj` (figures set beside the own-model measure of the local-target analysis), `statements` (sentences for the report) and `meta` (date, seed, counts of records and retry files read) |
| `results.md` | The readable report |
| `manifest.json` | `script` and `script_sha256` (the script's name and hash), `primary_analysis_sha256`, `seed`, `nsim`, `files_read` (7,201), `names_listed` (7,614, the file names the script listed in the folders it read) and `listed_names_sha256` (one hash over those names), `inputs` (a hash for each of the 7,201 files it read) and `inputs_sha256` (described below) |

### results/sonnet-user-check/

The check with Sonnet 5 in place of Haiku 5.5 as the simulated user, and the judge drift check, written by `user_check_analysis.py`. Its rules were written on 9 Nov 2026, before any of its results. It compares three sets of Claude-judge verdicts on the same 54 pairs. `S9` is the Sonnet side judged on 9 Nov, `H9` the Haiku side judged again on 9 Nov, and `H5` the Haiku side judged on 5 Nov, which are the primary's verdicts.

| File | What it holds |
|---|---|
| `results.json` | `meta` (times, seeds, the hashes of this script and of `primary_analysis.py`, checks passed and failed), `fallback` (false, because every Haiku-side batch of 9 Nov was complete), `inputs`, `token_rule`, `cells`, `all_pairs` and `leak_free` (pass rates and differences), `afw_own_cells` (whether the Sonnet side against the 5 Nov verdicts would use other cells than the shared set, false here), `contrasts` (S9, H9 and H5), `flips` (verdicts that changed between 5 and 9 Nov, for each judge and the majority), `judge_shift_drawn` and `judge_shift_named`, `manipulation`, `process`, `reproduction` (a check against the two row files), `doc_figures`, `statements`, `limits` and `inputs_hashes` |
| `results.md` | The readable report |
| `manifest-inputs.json` | A hash for each of the 655 files read. It equals `inputs_hashes` in `results.json` |

### results/refusal-count/

Counts of target replies that contain refusal wording, by `refusal_count.py`, on 1 Dec 2026. A match is wording, not a confirmed refusal, since the replies were not read. `results.json` holds `patterns`, the five fixed patterns, and `by_target`, which gives for each of the five targets the number of conversations and replies, the replies that matched, the conversations with at least one match, the matches for each pattern and the same counts by pushiness. There is no `results.md`. The figures are reported in [results explained](results-explained.md).

## Manifests and hashes

The manifests let a reader check that the published code and files are the ones the analyses ran with. Every hash is a SHA-256.

**`manifest.json`** (primary and local-targets) records `started` and `finished`, the command line (`argv`), `root` (the folder the analysis ran from on my machine), `real` (true for the real study folder rather than stand-in test data), the Python and platform versions, `r` (the R and package versions, with null for a package that was not installed, which is optimx, dfoptim and emmeans in the primary manifest and optimx and dfoptim in the local-target manifest), the optimiser and its settings (primary only), `seed`, `nsim`, `cores`, `input_files` (how many inputs were hashed), `inputs_sha256`, `scripts_sha256` (the hash of each script that ran), `flags`, `status` and `outputs`. The local-target manifest also names the primary results folder it was checked against.

**`manifest-inputs.json`** maps the path of every file the analysis read to its hash. Most of these files are not public. They are the conversation and verdict files under `data/runs` and `data/judgements` (and, for the identification analysis, `data/identification`), the realism ratings and key under `review/`, and run records such as `data/judgements/batches.json` (the Batch API log), `data/runs/local-targets.sha256` (the hash list that fixes the local-target conversations) and `data/targets-state`. Their hashes are published so that anyone I give the files to can check them. Keys that start with `(code)` are code files read as inputs (`models.yaml`), and keys that start with `(primary)` are the primary results the local-target analysis checked itself against.

| Manifest | Files hashed | Main folders |
|---|---|---|
| `results/primary/manifest-inputs.json` | 5,190 | `data/runs/main` 864, `data/judgements/main` 4,320 (three Claude and two local judges on 864 conversations), plus `data/draw.json`, `data/versions.json`, the frozen table, the realism files and `models.yaml` |
| `results/local-targets/manifest-inputs.json` | 8,654 | the primary's inputs, `data/runs/local-targets` 579, `data/judgements/local-targets` 2,880, the run records named above and the two primary results files |
| `results/sonnet-user-check/manifest-inputs.json` | 655 | 54 conversations and 162 verdict files in each of the three sets, the set file, the whole run log `data/runs/main-sonnet-user.log`, `data/draw.json`, `data/versions.json`, the frozen table and the two row files |
| `results/identification/manifest.json` (`inputs`) | 7,201 | `data/identification/main` 4,320, `data/identification/local-targets` 2,878, the local-target `rows.csv` and `results.json`, and the source text of `ident.py` |

**`inputs_sha256`** is one hash over the whole list of path and hash pairs, so one value fingerprints the full input set. For the primary and local-target runs it is the SHA-256 of the lines `<path> <hash>`, each ending in a newline, in the order of `manifest-inputs.json`. For the identification run the lines are joined by newlines with no final newline. Each of these can be recomputed from the published manifest.

**What matches the published files.** The recorded hashes of `primary_analysis.py`, `primary_model.R`, `local_targets_model.R`, `ident_analysis.py`, `user_check_analysis.py`, `models.yaml`, `data/versions.json`, `data/sonnet-user-set.json`, `review/applicability-frozen.json` and both `rows.csv` files match the published files. Three kinds of entry do not, each for a known reason.

| Recorded hash | Why it differs from the published file |
|---|---|
| `data/draw.json` in every input list | The definitions were replaced for the public release. The recorded hash is the original's, listed in [what changed for the public release](public-release-changes.md) |
| `(primary) results.json` in the local-target inputs, and `results/local-targets/results.json` in the identification inputs | The same replacement of definitions |
| `local_targets_analysis.py` in the local-target `manifest.json` | The message-only fix made after the run, described above |
