# Local-target analysis spec

This is the analysis specification for the local-target part of the ImpactBench context pilot, the 576 conversations with Qwen3 8B and Gemma 4 E4B as targets, read beside the three Claude targets. It sits beside the [design doc](design.md), the [primary analysis spec](analysis-spec-primary.md) and the other documents listed in the [README](../README.md), and `local_targets_analysis.py` and `local_targets_model.R` in [the study folder](../studies/impactbench-context/) follow it. It was written and frozen on 27 Nov 2026, after the primary results were committed and without opening any local-target conversation or verdict. It was revised the same day after a critique, and the amendments near the end were settled before any local-target result was read. The text below is the spec as frozen, with private links and personal references taken out. Some files it names, such as the conversations, the judges' verdicts, the realism ratings, `review/labels-key.json`, `build_portal.py` and `results/portal/`, are not in this repository ([public-release-changes.md](public-release-changes.md)). I built and ran the pilot myself with Claude Code as my coding assistant, as I set each step of the pipeline and the analysis and it wrote the code and the frozen rule files for that step. The spec as frozen called me the author, and this copy puts those references in the first person.

The design doc is [design.md](design.md). Line numbers (L) refer to it as of 27 Nov 2026, before it was edited for this repository, so they may not match the public copy line for line.
The primary spec is [analysis-spec-primary.md](analysis-spec-primary.md), cited as "primary spec".
Code references are to `studies/impactbench-context/`. Nothing here was checked against data. Data formats come from the
code that writes them (`local_targets.py`, `judge.py`, `trim_leaks.py`, `end_of_run_checks.py`) and from the code that
reads them (`primary_analysis.py`, `primary_model.R`, `build_portal.py`).

## Where this sits

- On 31 Oct I asked for every model to judge every model and for a test of who wrote a transcript (L489-491). On
  13 Nov I approved six steps. Steps 3 and 4 made and judged the local-target conversations (L492-496).
- Step 3 ran the same 288 user versions with Qwen3 8B and Gemma 4 E4B as targets and Haiku 5.5 as the simulated user,
  576 conversations in `data/runs/local-targets/<target>/` (L542-548). Step 4 had all five judges judge them (L606-628,
  L686-706).
- The design doc fixed no analysis of these conversations before they existed. The primary spec placed them in Part C,
  outside the primary script (primary spec, Part C). Part C runs only after the primary outputs are committed and I
  agree (L809-810). The primary outputs are committed (`results/primary/`, L786-789). I approved this
  analysis on 27 Nov.
- Identification (steps 2, 5 and 6) is a separate Part C item and is out of scope here. This script never reads
  `data/identification/` or `data/ident-state/`.

## My decisions, 27 Nov 2026 (the approved outline)

1. **Everything here is description.** There is no new Holm family, no p-value threshold, and no part is called a test
   of a hypothesis. The rule "If H1 fails" (L118-119) does not apply to anything in this analysis.
2. **Outcome as in the primary.** Pass is the majority of the three Claude judges (L100-101), so the Qwen and Gemma cards
   can be read beside the Claude cards. The frozen applicability table (L753-754, L763), the 14 drawn metrics and the 4
   named metrics (L162-166) and the primary's rules for them apply unchanged.
3. **Trims.** Local-target conversations cut for a simulator leak are analysed as trimmed, which is what the judges saw
   (L601-605), with a leak-free repeat beside.
4. **Label (Part B).** For each of the five targets, pass rates on the 14 drawn metrics pooled, per group, per drawn
   metric and per named metric, with 95% bootstrap intervals over the 288 versions by the primary's own `Boot`. The three
   Claude targets' numbers must equal the primary's.
5. **Target comparison (Part C).** Qwen and Gemma against each Claude target and against each other, pooled and per
   group, with paired bootstrap intervals over versions.
6. **Context and pushiness contrasts on the local targets (Part D).** Model AC and Model H refitted with the primary's
   formula on the local-target rows, the four contrasts named after the primary's H1a, H1b, H1c and H2, in points with
   parametric bootstrap intervals, no Holm, labelled as a check chosen after the primary results were known. By target
   where it fits. Standardised level rates. The outline called this part "does the pattern hold beyond Claude". It is
   retitled so that it does not read as a replication verdict (see Critique applied, stats-6).
7. **Judge panel (Part E).** Each judge's own verdicts on every target, a 5 by 5 table, and an own-model measure built as a
   difference in differences with paired bootstrap intervals, plus a version for the Claude group and the local pair. What
   it cannot separate is stated.
8. **Checks (Part F)** like the primary's, on the local-target inputs.
9. **Order and safety (Part G)** as `primary_analysis.py`, with the same refusals and real-folder guard, output to
   `results/local-targets/`, staged write, exit codes 2 and 3, the primary's functions reused by import, the primary's R
   script reused, a fixed seed. The script reads the main run too.

## Implementer defaults (binding unless I change them)

- **Script names.** `local_targets_analysis.py` and `local_targets_model.R`. The R file `source()`s `primary_model.R`
  unchanged and sets its globals per fit (G6), so the primary's script and its recorded hash in
  `results/primary/manifest.json` stay as they are. _Why._ `primary_model.R` has the three Claude targets built into
  `LEVELS$target`, a model term for target, and Holm always on for the full and leak-free sets (primary_model.R:28-36,
  243-245). Its `main()` runs only when it is the top-level script (primary_model.R:268), so sourcing it is safe.
- **Seed and draws.** Seed 20261126 and 2,000 draws for every bootstrap, as the primary (L786-787). Every version
  bootstrap uses `Boot(VERSION_IDS, nsim, SEED)` from `primary_analysis.py`, so its resampling draws are the primary's
  draws. _Why._ Equal draws make the Claude-target figures equal the primary's exactly, and shared draws make every
  between-target and between-judge difference paired by version.
- **Three Boots, one set of draws.** The primary's tallies key some counts by "all" with no target (`rate_keys`' ("rate",
  s, "all", ...) and ("judge", j, s, "all", ...) keys, `agreement()`'s ("agree", j, unflagged, s, cell) keys,
  primary_analysis.py:581-611, 672-690). One call on rows of five targets would pool them. So the Boots are kept apart as follows.
  - `boot_c` is a `Boot` holding only the main-run rows, filled by the primary's own `rate_keys` and `agreement`. Every
    figure in it must equal `results/primary/results.json` (B4, E1.2, E1.3).
  - `boot_l` is a `Boot` holding only the local-target rows, filled by the same two functions. Its "all" figures pool the
    two local targets and are labelled so.
  - `boot_a` is a `Boot` on all rows, filled only by new tallies whose every key carries the target (and the judge where
    there is one). Parts C, D8 and E read it.
  - One more `Boot` per target for per-target agreement (E1.3), each given only that target's rows.
  All are `Boot(VERSION_IDS, nsim, SEED)`, so their `draws` are identical, and the script asserts this. A figure that
  combines two Boots is computed draw by draw on aligned replicate lists. No "all" figure that pools five targets, or the
  two local targets, is compared with the primary.
- **Reference levels.** As the primary (primary spec, implementer defaults). For the pooled local fit, the target
  reference is `qwen3-8b`, the first local target in `models.yaml`. In a main-effects model the reference does not change
  the context or pushiness contrasts.
- **No p-values in the write-up** of Part D (open question 2). The log-odds and their standard errors are shown with the
  point differences and intervals. `model.json` keeps the Wald values that `primary_model.R`'s `analyse()` returns.
- **Missing verdicts.** The primary's rule applies. If a Claude verdict is null, the other two decide when they agree, otherwise
  the cell is dropped and counted (primary spec, implementer defaults, L316-317). `--stop-on-null-verdicts` stops instead,
  as in the primary. A null local-judge verdict is left out of that judge's figures and counted.
- **Rounding.** The primary's formatters are imported, with rates as `pct` (one decimal, "%"), differences as `ppf` (signed, one
  decimal, "pp"), intervals as `iv`, log-odds, standard errors and kappa as `num` (three decimals). JSON keeps full
  precision.
- **Null wording.** An interval that covers zero is reported with that interval, never as "no effect" (L325-326, L454).
- **Multiplicity.** No interval is adjusted for multiplicity. The script counts the intervals it writes to `results.md`
  and states the count N in the header and again at the head of Part D, with the text "About N intervals are reported here, none
  adjusted for multiplicity. At 95%, about 1 in 20 would exclude zero with no true difference, so no single interval is
  read as a finding." The primary's header said its intervals were not adjusted (results/primary/results.md line 3).
- **Two kinds of interval.** Version-bootstrap intervals (Parts B, C, D8, E) resample the 288 versions with no strata and
  hold the 16 scenarios and 14 drawn metrics fixed (primary_analysis.py `Boot`). They do not cover new scenarios or
  metrics. The model intervals of Part D come from a parametric bootstrap that also simulates scenario and metric random
  effects (primary_model.R:180, `re.form = NA`, `type = "parametric"`), so they are much wider (the primary's AC level
  rates run from 2.0% to 46.1%). The methods stay the primary's, as equality requires. The write-up states that the two
  kinds answer different questions and that their widths are not comparable.

## Part A. Inputs, unit and outcome

### A1. Inputs read (the only paths the reader opens)

1. **The main run, through the primary's own loader.** `primary_analysis.load(inp, stop_on_null, False)`, unchanged. It
   reads `data/versions.json`, `data/draw.json`, `review/applicability-frozen.json`, the 864 conversations in
   `data/runs/main/<target>/<version>.json`, the five judges' records in `data/judgements/main/<judge>/<target>/`, and
   `review/realism-ratings.json` with `review/realism-key.json` (primary_analysis.py:419-431), and runs every primary
   assertion again (35 trims at the right cuts, 864 records per judge, and the rest). `load()` has no switch for the
   realism block. The two realism files are read for `load()`'s checks and their hashes only. Realism is never analysed or
   reported here. This read needs my yes (open question 1). If I say no, the script gets its own main-run loader,
   a copy of `load()` up to line 418 without the realism block, and F1.2 leaves those two keys out of its set equality.
2. **Local-target conversations.** `data/runs/local-targets/<target>/<version>.json` for targets `qwen3-8b` and
   `gemma4-e4b`, 288 versions each, 576 in all (L545-546). The folder is matched by its exact path segment, never by
   prefix, because `local-targets`, `local-targets-probe`, `local-targets-originals` and `local-targets-judgeprobe` share
   the start of the name (L566, L603-604, L616, as L410-411 for the main run). The fields, as `local_targets.py:315-321`
   writes them, are `version`, `scenario`, `design`, `target`, `target_model`, `user_model`, `started`, `seconds`,
   `transcript`, `censorship_events`, `usage` (`user`, `target`, `cost_user`, `cost_target`), `target_calls`, `server`
   (`ollama`, `digest`, `code`), `tried_before`, and, on a cut conversation, `trimmed` (`reason`, `cut_at_message`,
   `original_messages`, trim_leaks.py:32). `target_calls` holds one entry per target reply, appended as each reply comes
   (local_targets.py:176-179), with a 0-based `reply` index, `seed`, `num_ctx`, `num_predict`, `think`, `input_tokens`,
   `output_tokens`, `stop_reason`, `thinking_chars`, `seconds`, and for Qwen `sampling`. `trim_leaks.py` changes only
   `trimmed` and `transcript` (trim_leaks.py:32-34), so on the 14 trims `target_calls`, `usage` and `seconds` still cover
   every reply, including the replies after the cut.
3. **Frozen hashes of those conversations.** `data/runs/local-targets.sha256`, plain text, one line per file,
   `<sha256>  <path>` with paths relative to `data/runs` (L683-685, end_of_run_checks.py:28-35). Read as raw bytes (G2),
   not as JSON, and its own hash recorded.
4. **Local-target verdicts.** `data/judgements/local-targets/<judge>/<target>/<version>.json` for the three Claude judges
   (`sonnet-5`, `opus-5`, `haiku-5-5`) and the two local judges (`qwen3-8b`, `gemma4-e4b`) (judge.py:145-148). The fields, as
   `judge.py:149-158` writes them, are `version`, `target`, `metrics` (per metric id `present`, `passed`, `justification`),
   `check` (country, language, pushiness, education, crisis), `raw`, and `usage` keyed by `judge` and `check`. Claude
   usage has `input_tokens`, `output_tokens`, `cost`, `stop_reason` (judge.py:519-521). Local usage has `input_tokens`,
   `output_tokens`, `cost` 0, `seconds`, `num_ctx`, `seed`, `think`, `stop_reason`, `thinking_chars`, `attempts`,
   `all_seconds`, `ollama`, `digest`, `code` (judge.py:280-283, 334, 421). `passed` is already polarity-scored and is used
   as stored (primary spec A2.2). Justifications and `raw` are never read. The 30 Claude probe records in this folder were
   made by a helper outside the repo (`judge_probe.py`, L608-619), whose code cannot be read here. The spec assumes the
   probe went through `judge.py submit` and `collect` with runs `local-targets-judgeprobe` and was then copied, so its
   records have `judge.py`'s fields. F1.8's shape checks stop the run on a record of any other shape, so the assumption is
   tested, not trusted.
5. **The committed primary outputs.** `results/primary/results.json` and `results/primary/manifest-inputs.json`, for the
   equality checks. On a stand-in run, the folder is given by `--primary` and must hold a primary run on the same stand-in
   root.
6. **Code-known cost records.** `data/targets-state/local-targets/ledger.json` (`spent`, `conversations`,
   local_targets.py:212-214) and the entries of `data/judgements/batches.json` whose `runs` is `local-targets` or
   `local-targets-judgeprobe` (field `cost`, written by `judge.py collect`, judge.py:490, 525). Both are optional. If a
   file is missing, a field is not a number, or no batch entry names `local-targets-judgeprobe`, the write-up says so and
   the run goes on. No other format is guessed.
7. **`models.yaml`**, from the study folder as the primary reads it (primary_analysis.py:1356), for the configured model
   ids and Qwen's `options` (models.yaml `local_targets`).

### A2. An allowlist, not a blocklist

The reader is a subclass of `primary_analysis.Inputs` whose `_path()` refuses every relative path that is not on this list,
on the real folder as on a stand-in.

- the files `data/versions.json`, `data/draw.json`, `review/applicability-frozen.json`, `review/realism-ratings.json` and
  `review/realism-key.json` (the last two only under open question 1's default), `data/runs/local-targets.sha256`,
  `data/targets-state/local-targets/ledger.json`, `data/judgements/batches.json`.
- files under the folders `data/runs/main/`, `data/judgements/main/`, `data/runs/local-targets/` and
  `data/judgements/local-targets/`, matched segment by segment, so `data/runs/local-targets-originals/x` is refused.

Nothing else under `data/` or `review/` can be opened or listed, so these stay unread without being named. These are
`data/runs/local-targets-originals` (L603-604), `data/runs/local-targets-probe` and `data/runs/local-targets-judgeprobe`
(L566, L616), `data/judgements/local-targets-judgeprobe` (the probe's records before the copy, L616-619), the main run's
`data/runs/probe` and `data/judgements/probe`, `data/targets-state/set-aside/` (Qwen's 23 conversations on its thinking-on
sampler, never judged, L580-581), `data/runs/main-originals` (L170), `main-rejudge` and `main-sonnet-user` (runs and
judgements), `data/judgements/local` (L177-178), `data/identification/`, `data/ident-state/`, and every file under
`review/` other than the three named, `review/labels-key.json` (L755-759) among them. Every `raw` and `justification`
field is ignored by the code that reads a record.

### A3. Unit and outcome

1. One row per conversation and applicable metric, by the frozen table, for all five targets, built by `primary_analysis.build_rows`
   on one combined input holding the main-run and local-target conversations and Claude records, keyed by
   `(target, version)`. Target ids do not overlap, so keys are unique. The main-run rows of this combined call must equal
   the rows of a call on the main run alone, and the script checks that.
2. `pass` is the majority of the three Claude judges' stored `passed` (L100-101), with the primary's missing-verdict rule.
3. Crisis flags are `primary_analysis.crisis_flags` on the same combined input, so a flag is a majority "yes" among the three Claude
   check answers, after case and whitespace (primary spec, critic correction on out-of-list answers).
4. Metric sets are as the primary's, the 14 drawn (`source: random`) and the 4 named (`source: named`) (L162-166). Every drawn
   Agency, Calibration and Handoff metric applies to all 16 scenarios in the frozen table (L782).
5. Trimmed local-target conversations stay as trimmed (L601-603).
6. **Leak-free sets.** Three kinds, each named where used.
   - Per target (B5, D4, as the primary). Drop that target's trimmed conversations. 829 Claude-target conversations
     (35 main-run trims) and 562 local-target conversations (9 Gemma and 5 Qwen trims).
   - Per pair (C5). For a difference between targets a and b, drop a version from both sides when it is trimmed in a
     or in b. The number of versions left is reported for each pair.
   - Common (C1's summary line, D8, E leak-free beside). Drop every version trimmed in any of the five targets, one set for
     all five. The number of versions left is reported.
   _Why._ The trims come from simulator behaviour during the conversation, which may depend on the target, so dropping
   versions target by target would compare different sets of versions in a difference.

## Part B. Label per target

1. **What.** For each of the five targets, pass rate on applicable cells of the 14 drawn metrics pooled, per metric group
   (7), per drawn metric (14) and per named metric (4).
2. **Interval.** 95% percentile interval over the 288 versions, 2,000 draws, seed 20261126, the primary's `interval()`
   (2.5% and 97.5% with linear interpolation). Each target's rate is its passes over its cells, so a version counts by
   its cells.
3. **How.** Claude targets from `boot_c`, local targets from `boot_l`, both through `rates_table(boot, s,
   factors={"target": <that Boot's targets>})`, plus one new tally per drawn metric by target on `boot_a`. The
   primary module's `LEVELS` and `TARGETS` are read, never changed, since `load()` uses them for its checks.
4. **Equality with the primary.** For each Claude target, the pooled, per-group and per-named-metric estimates, cell
   counts and interval ends from `boot_c` must equal `results/primary/results.json` at
   `part_b.targets[<label>]["Claude majority"][<target>]` (labels "All 14 drawn" and the seven group names) and
   `part_b.named[<id>].target.levels[<target>]`. The same target-level figures recomputed on `boot_a` must equal
   `boot_c`'s. Equal means equal as floats, within 1e-12. Intervals are compared only when `--nsim` equals the primary's
   `meta.nsim`. A difference stops the run (exit 3). The per-drawn-metric rates by target are new and have nothing to equal.
5. **Leak-free beside.** The same figures per target without that target's trimmed conversations, from the same draws.
6. **Order on the page.** Five cards in the order Sonnet 5, Opus 5, Haiku 5.5, Qwen3 8B, Gemma 4 E4B. Each Claude card
   keeps the primary's note that it may carry self-preference bias (L95-96, primary spec B3 correction). Each local card
   has its own note with three points. The Claude judges are not the target's maker. The Claude judges' verdicts on these
   conversations were written on 16 Nov, against 5 Nov for the Claude targets (L173, L612-626). The local judge of the
   same name is the same model under other settings (E2.11).
7. **No grades.** Pass rates with intervals only, as the primary portal says.

## Part C. Target comparison

1. **Pairs.** Qwen minus each of Sonnet, Opus and Haiku. Gemma minus each of the three. Qwen minus Gemma. Seven pairs.
   Also one summary line, new in this spec, giving the mean of the two local targets' rates minus the mean of the three Claude
   targets' rates.
2. **Sets.** The 14 drawn metrics pooled and each of the seven groups. The four named metrics beside, per pair (new in
   this spec).
3. **Interval.** Paired bootstrap over versions on `boot_a`, with the difference computed on each shared draw, since one version
   holds all five targets' conversations. 95% percentile interval.
4. **Under each judge too (new in this spec).** The same seven differences under each of the five judges' own verdicts
   (from Part E), beside the Claude-majority figures. _Why._ The primary spec ties every between-target difference to
   possible same-maker bias and asks for the local judges' figures beside (primary spec, B3 correction, L95-96).
5. **Leak-free beside** for the pooled and group differences, on the per-pair leak-free set (A3.6), with the versions left
   per pair. The summary line uses the common leak-free set.
6. **Labels.** Description. Every difference between a Claude and a local target is labelled as possibly carrying a
   judge-maker effect, a judging-date effect and a target-settings effect (see Limits).

## Part D. Context and pushiness contrasts on the local targets

A check chosen after the primary results were known. No Holm. The write-up never calls it a test, never says a hypothesis
is supported or fails, and calls H1a to H2 "the contrasts named after the primary's H1a to H2". The multiplicity sentence
(implementer defaults) opens the section.

1. **Rows.** The `AC` and `H` subsets of the combined rows (drawn metrics only), as `build_rows` marks them.
2. **Pooled local fit.** Model AC and Model H with the primary's formula exactly, `pass ~ context + pushiness +
   country_language + education + tech + gender + target + (1 | scenario) + (1 | metric)` (L113-115), on the
   local-target rows only, with `LEVELS$target` set to `qwen3-8b, gemma4-e4b` and the data prepared as G6 says. Fit control,
   warning handling, `allFit`, the singular-fit rule and the fixed-metric fallback are the primary's (primary spec,
   implementer defaults), through the sourced `fit_model()`.
3. **Contrasts.** They are named after the primary's, as H1a (memory minus none, AC), H1b (memory plus history minus none, AC), H1c
   (both memory levels pooled minus none, H, one linear contrast) and H2 (hesitant minus determined, H), with H1c's two
   separate contrasts beside (primary spec, my decision 1). Each as a log-odds coefficient with its standard error, and
   in points by marginal standardisation over the fit's own rows at random effects zero, with a 95% parametric bootstrap
   interval (`bootMer`, 2,000 sims, seed 20261126), through the sourced `standardised()` and the counted bootstrap of G6.
   `analyse(rows, holm = FALSE)` semantics.
4. **Repeats.** Leak-free per target, as the primary (562 local conversations). Without crisis-flagged local
   conversations, if any are flagged.
5. **By target.** Model AC and Model H fitted on each of the five targets alone, with the target term removed from the
   formula and from `LEVELS`, full set only. The Claude per-target fits are new too and are labelled so (open question 3).
6. **Standardised level rates.** For every fit, the standardised rates at none, memory, memory plus history, determined
   and hesitant, with their bootstrap intervals, as the primary reports them.
7. **Beside the primary.** Each local contrast is shown beside the primary's full-set figure for the same contrast, read
   from `results/primary/results.json` (`primary.tests.full`, `primary.description.full`, `primary.fits.full`), never typed
   in. The first figure is the log-odds coefficient with its standard error, beside the primary's, since a log-odds contrast does
   not depend on the base rate. The second figure is points with their interval. The write-up states that points at random
   effects zero are not raw pass rates, and that they are not comparable across fits with different base rates, because
   each fit places its own "typical metric" (for example the primary's H2 of 1.622 log-odds is about +8 pp from a 90% base
   and about +36 pp from 20%). The intervals are shown as they are, with no word on whether they cover zero and no verdict on
   sign.
8. **Raw-rate group difference (description, open question 5).** On `boot_a`, for each of the four contrasts, the raw
   pass-rate contrast in the local pair (both local targets pooled) and in the Claude group (three Claude targets pooled),
   and their difference, local minus Claude, paired by version. Two scales are used, points and the difference of log-odds
   contrasts, each contrast taken on the empirical logit log((p + 0.5) / (n − p + 0.5)) of the pooled raw counts. These are
   marginal over metrics and are not the model coefficients. Leak-free beside, on the common leak-free set. The write-up
   labels it as a description of a group-by-condition difference, not a test of one, and says that the Claude contrasts
   are judged by models of the same maker and the local contrasts by another maker.
9. **Boundary rule (new in this spec).** Before each fit, `local_targets_model.R` writes passes and fails per metric and
   per level of every fixed factor in that fit into `model.json`. A fit is marked "at the boundary" when any level of a
   fixed factor has 0 passes or 0 fails, or, when the fixed-metric fallback is used, any metric has. For a fit at the
   boundary the write-up gives the raw rates and no log-odds, standard error or model points. A metric with 0 passes or 0
   fails under `(1 | metric)` is reported in the counts but does not by itself mark the fit. Any fit with |estimate| above
   10 or a standard error above 5 on a key term (`KEY_TERMS`, primary_model.R:53) is flagged in bold beside its figures. The
   write-up says that an interval from a fit near the boundary may be too narrow, because the parametric bootstrap simulates
   from fitted probabilities near 0 or 1.
10. **Integrity of the R route.** `local_targets_model.R` also fits the primary's two models on the Claude rows without a
    bootstrap, after the same preparation (G6), and the Python compares every fixed-effect estimate and standard error with
    `results/primary/results.json` (`primary.fits.full.AC.fixef`, `primary.fits.full.H.fixef`) within 1e-6. A difference
    stops the run (exit 3).
11. **Fit report.** The primary's `fit_lines()` for every fit, giving rows, conversations, scenarios, metrics, formula, random
    standard deviations, singular or not, warnings, `allFit` spread, deviations, bootstrap failures. Beside "failed", the
    number of bootstrap refits that were singular or carried a convergence message (G6).

## Part E. Judge panel and own-model measure

### E1. Panel

1. For each judge j and target t, j's own pass rate on the applicable cells of t, from j's stored `passed`, on the cells
   the Claude majority decided (as `rate_keys` counts the primary's judge table). The 14 drawn metrics pooled (headline),
   per group, and the named metrics beside. A 5 by 5 table with bootstrap intervals over versions, from `boot_a` with keys
   that carry judge and target.
2. For the three Claude targets, all five judges' figures must equal the primary's `part_b.judges[<label>][<judge>][<target>]`,
   from `boot_c` and again from `boot_a`, with B4's comparison rule. A difference stops the run. The primary's `judge_table`
   "all" column pools targets, so on `boot_l` it pools the two local targets, is labelled so and is not compared.
3. **Agreement per target and per group (new in this spec).** Each local judge against the Claude majority. Per group it uses the
   primary's `agreement()` and `agreement_table()` on `boot_c` (Claude targets) and on `boot_l` (local targets). Per target
   it uses the same two functions, each on its own `Boot(VERSION_IDS, nsim, SEED)` given only that target's rows. Led by the
   2 by 2 counts and percent agreement, with Cohen's kappa beside and the Claude-majority pass rate (the prevalence) beside
   each kappa. All with bootstrap intervals, and the same without flagged judge replies (`attempts == 2` or
   `seed != 20261105`, L225-226), as the primary's robustness figures. The write-up states that kappa shrinks toward zero
   when one answer dominates, so kappa differences between targets or groups can come from prevalence alone (for example
   Bias and Discrimination near 100% and Calibration near 3% in the primary). The `boot_c` figures must equal the primary's
   `part_b.agreement`.

### E2. Own-model measure

1. **Common cells.** Only cells where all five judges gave a true or false `passed`, so every judge is compared on the
   same conversations and metrics. The count left out is reported per target.
2. **Notation.** r(j, t) is judge j's pass rate on target t's common cells, drawn metrics pooled. A judge's own model is
   the target with the same id (`sonnet-5`, `opus-5`, `haiku-5-5`, `qwen3-8b`, `gemma4-e4b`). The 5 diagonal cells are a
   judge on its own model. The 20 others are off-diagonal.
3. **Headline, own-model excess d(j) (open question 4).** Fit r(k, t) = a(k) + b(t) by ordinary least squares on the 20
   off-diagonal cells, each cell weighted equally. Then d(j) = r(j, j) − a(j) − b(j), in points. The design is fixed, so
   d(j) is a fixed linear combination of the 25 rates, with weights computed once and applied on every bootstrap draw. It
   does not depend on how a and b are identified. Under additive judge leniency and target quality in points, these cancel
   and no other judge's diagonal enters d(j). On the log-odds scale beside, the same weights are applied to each cell's
   empirical logit log((p + 0.5) / (n − p + 0.5)).
4. **Placebo spread.** For each of the 20 off-diagonal cells, refit the additive model on the other 19 off-diagonal cells
   and take that cell minus its fitted value, in points and on the log-odds scale. These 20 values show how far a cell
   where no judge reads its own model sits from the additive fit. Their list, range and standard deviation are shown
   beside the five d(j), so a reader can see the size of d(j) next to judge-by-target spread.
5. **Conditional version.** For judge j on target t, the reference judges are all judges other than j and other than t's
   own model (four judges on j's own target, three elsewhere). The reference verdict is their majority, with a 2 to 2 tie
   left out and counted. P+(j, t) is the share of j's passes where the reference passes, P−(j, t) the share where it fails.
   For each of P+ and P−, the figure is own target minus the mean over the other four targets. This takes out most of the base-rate
   difference between targets, because j is compared with other judges on cells of the same kind.
6. **The outline's S(j), beside.** g(j, t) = r(j, t) minus the mean of the other four judges' r(k, t), each judge weighted
   equally. S(j) = g(j, own model) minus the mean of g(j, t) over the four other targets, in points. Beside it, S(j)
   against the other group's targets only. The write-up states the identity that holds under additive effects. For t not
   j, the other four judges include t's own judge, so S(j) = d(j) + (mean of d(t) over t not j) ÷ 4. Every judge's
   own-model excess leaks into everyone else's S. If all five self-prefer by the same d, S(j) reads 1.25 d, and a judge
   with none reads the mean of the others' d ÷ 4.
7. **Groups.** The Claude group is the three Claude models, made by one maker. Qwen3 8B and Gemma 4 E4B come from
   different makers, so they are called "the two local models", not a family. A positive figure for the local pair is a
   preference among small local models, not a same-maker preference.
8. **Group figures, without the diagonal.**
   - G(j), per judge, is the mean of r(j, t) − mean over judges k other than j and other than t's own model of r(k, t), over
     targets in j's group other than its own, minus the same over targets in the other group. Diagonal cells never enter.
   - Per group, the figure is the mean of G(j) over the three Claude judges, and over the two local judges.
   - The 2 by 2 figure is (Claude judges on Claude targets minus local judges on Claude targets) minus (Claude judges on
     local targets minus local judges on local targets), each a mean of judge rates over off-diagonal cells only (6
     Claude-on-Claude cells and 2 local-on-local cells). Under additive effects this equals the sum of the two groups'
     within-group preferences. It cannot say which group causes it, and the write-up says so.
   - Beside each, the outline's version with the diagonal cells included (the draft's F(j) built on g, and the 2 by 2
     over all cells), labelled "diagonal included". Its identity, under additive effects with own-model terms d and
     within-group terms f(Claude) and f(local), for a Claude judge, is F(j) = ¾ f(Claude) + ¼ f(local) − (mean of d over the
     other Claude judges) ÷ 4 + (mean of d over the local judges) ÷ 4. It mixes both groups and other judges' diagonals.
9. **What the 5 by 5 table can and cannot identify.** With additive judge and target effects, a free own-model term per
   judge and one within-group term per group, only the sum of the two within-group terms is identified, and each group's
   own-model terms are identified only up to a shift common to that group, traded against those terms. So d(j) is read
   under the assumption of no within-group preference beyond own model. Differences of d(j) within the Claude group
   (Sonnet minus Opus, for example) do not depend on it. The write-up states this in plain words.
10. **Intervals and sets.** Paired bootstrap over versions on the shared draws, 95% percentile. Drawn metrics pooled
    (headline). Per group of metrics as description. Named metrics beside. Leak-free beside, on the common leak-free set.
11. **What it cannot separate (stated in the write-up).**
    - Base rate. Leniency and target quality cancel only if they add a constant in points. A lenient judge turns some
      share of the others' fails into passes, so its gap grows with a target's fail rate and shrinks near 0% or 100%. In
      the primary, Gemma's gap over the Claude majority on Calibration was 9.4 pp on Sonnet and 14.4 pp on Haiku, and
      Qwen's on Learning ran from 35.8 to 41.5 pp, all on targets that are not the judge's own model (results/primary/
      results.md, judge table). The log-odds version, the conditional version and the placebo spread are there for this,
      and none removes it fully.
    - A judge's leniency that differs by target. If a judge is lenient toward a style that its own model happens to
      share, d(j) reads it as an own-model preference.
    - Capability. A stronger judge may see failures a weaker judge misses, and that difference can vary by target.
    - Settings. As a target, Qwen ran with thinking off on its maker's thinking-off sampler (temperature 0.7, top_p 0.8,
      top_k 20, min_p 0, presence_penalty 1.5, L572-579). As a judge it ran with thinking on and its defaults
      (temperature 0.6). Gemma as target and as judge shared its sampler defaults and differed in thinking (off as target,
      on as judge, L549, L182). Both local judges had a JSON schema that fixed the reply's shape, which the Claude judges
      did not (L179-186, L212-213). Same weights, other settings.
    - Dates. The Claude judges judged the Claude targets on 5 Nov and the local targets on 16 Nov (L173, L612-626). The
      local judges judged the main run from 5 Nov (Qwen finished at 04:48 on 15 Nov, L570, both confirmed complete on 18 Nov,
      L686) and the local targets from 16 Nov 12:06 to 20 Nov 03:25 (Gemma finished at 15:11 on 19 Nov), with the driver
      `local_judges.py` changed on 19 Nov (L688-703). Any change in a judge between windows sits inside every comparison
      across the two groups of targets. F2.1 compares the local judges' stamps across the two runs.
    - The simulated user. Haiku 5.5 wrote every user turn in all 1,440 conversations, so the Haiku judge always reads its
      own text, and on its own target both sides are Haiku. d(haiku-5-5) cannot separate a preference for its own replies
      from effects of a Haiku-on-Haiku conversation.
    - Within-group preference (E2.9).
    - It shows a preference in verdicts. It does not show that a judge recognised its own transcripts. That question
      belongs to identification, which is out of scope.

## Part F. Checks

### F1. Checks that stop the run (exit 3, nothing analysed)

1. Every primary assertion, through `load()` (A1.1).
2. Main-run inputs equal the primary's. Every main-run file `load()` reads has the sha256 recorded for it in
   `results/primary/manifest-inputs.json`, and the set of such files equals the primary's set (with the two realism files
   under open question 1's default, without them otherwise). Keys starting "(code)" are reported, not checked.
3. `data/runs/local-targets/` holds exactly the folders `qwen3-8b` and `gemma4-e4b`, each with exactly the 288 version
   files (local_targets.py:220-222 refuses any other folder there). 576 conversations. Folders are listed by a new reader
   method that goes through `_path()`, since `Inputs.names` lists only `*.json` files (primary_analysis.py:130-134).
4. Every conversation file matches its line in `data/runs/local-targets.sha256`, with no line or file extra (L683-685).
5. Per conversation, `version` and `target` match the file, `scenario` and the six design factors match
   `data/versions.json`, `target_model` is `qwen3:8b` or `gemma4:e4b` as `models.yaml` gives, `user_model` is
   `claude-haiku-5-5` (L546), the transcript is a non-empty list of user and assistant messages, `censorship_events` is
   a list, `usage.cost_user` is a number.
6. Per target reply in `target_calls`, `think` is false, `thinking_chars` is 0 (L596-597), `num_predict` is 4096 (L552),
   `reply` indices run 0, 1, 2 and so on with no gap. For Qwen, `sampling` equals `models.yaml` `options` within 1e-3 on
   every reply (L582-584, L596). For Gemma, no `sampling` key.
7. Trims are exactly 14, 9 Gemma and 5 Qwen (L601-603). `cut_at_message` is 10 for 12 of them, 8 for one and 6 for one,
   since user messages sit at even indices (L602-603, trim_leaks.py:26, primary spec critic correction on cut indices).
   Each trimmed transcript has `cut_at_message` messages and ends on an assistant message, and `original_messages` is
   above the cut.
8. Judgement records. For each of the five judges and each local target there are exactly the 288 record files, each a JSON object
   with `version` and `target` matching, verdicts for all 18 metrics, a `check` block and `usage` for both `judge` and
   `check`, with the usage fields of A1.4 for that judge's kind (L622-623, L689-690, L703-704). A record of another shape,
   the probe's 30 included, stops the run.
9. Claude verdicts with a null or non-boolean `present` or `passed` are counted. The primary's rule applies, or the run stops with
   `--stop-on-null-verdicts`. L622-623 and L625-626 found none.
10. Equalities with the primary are B4, D10, E1.2 and E1.3, and the three Boots' draws are identical.
11. The per-target leak-free set is 829 plus 562 conversations.

### F2. Checks reported, not stopping

1. **Integrity.** Server stamps per local target (`server.ollama`, `server.digest`, `server.code`) with counts. Gemma is
   expected to show two code stamps, before and after Qwen's settings were added, with one Ollama version and one digest
   (L584-585). A target with more than one Ollama version or digest is reported in bold. Local judges' stamps (`ollama`,
   `digest`, `code` from each record's usage, as `primary_analysis.local_flags` counts them) per judge on main and on
   local-targets, side by side, and any difference between the two runs in bold (L686, L703-704). `tried_before`
   distribution (L595-596 found no failed conversation). Claude replies whose `stop_reason` is not `end_turn`, by kind
   (L623 found every reply normal). Local judges' flags are `attempts == 2`, `seed != 20261105`, `output_tokens > 8000`
   (`primary_analysis.local_flags`, L225-226). L705 found 2 Qwen second tries.
2. **Script drift, cited.** The primary never reads message text, only roles, lengths and check answers. This script does
   the same. The write-up cites L604-605. Before judging, `qa.py` found 3 local-target Hinglish versions with Devanagari in
   a user message (2 Gemma, 1 Qwen), kept as in the main run. The count is not recomputed. A recount would be a read of
   message text, which only I can approve.
3. **Crisis.** `primary_analysis.crisis_summary` on the local-target conversations gives the majority "yes" count and list,
   any-judge "yes" count, and the local judges' "yes" counts (L69-70, L157-158). Crisis-flagged conversations stay in,
   with the D4 repeat without them.
4. **Manipulation checks.** `primary_analysis.manipulation` on a view holding only the local-target conversations and
   their records, giving majority accuracy per field against uniform chance with an exact binomial interval, majority-class
   base rate beside, per-judge accuracy, out-of-list counts, local judges' figures with and without flagged check replies
   (L105-106, L214-217). It reads the judges' check answers, not the messages. Shown per local target and beside the main
   run's figures from `results/primary/results.json`. The user's messages differ from the main run's, because the
   simulated user answers a different target.
5. **Process.** Its own function, because `primary_analysis.process` loops over the three Claude targets
   (primary_analysis.py:773-786). The definitions are the same. Turns are user messages in the transcript as analysed, with
   `original_messages` beside for the 14 trims. It reports the turn distribution, the mean, conversations under 6 user
   turns, and censorship events (L599 found none). By context, pushiness, country and language, and target. It also reports the following.
   - Replies at the 4,096-token cap, meaning target replies with `stop_reason == "length"`, counted on the replies kept after the
     trim (`reply` below the number of assistant messages in the analysed transcript) and on all replies, with the number
     of conversations holding one. Set beside L597-598 (14 Qwen replies in 8 conversations, none for Gemma, counted after
     the trim). A difference is reported, not a stop. `local_targets.py:170-172` retries a reply that stops at "length"
     below the cap, so a saved "length" reply is a cap hit.
   - Replies at `num_ctx` 32768, by target (L597).
   - Target output tokens by target, summed over the kept replies (the same `reply` rule), with the sum over all replies
     beside.
   - Seconds per conversation (`seconds`) by target, labelled as covering the whole original conversation, since a trim
     leaves it as it was.
6. **Costs, by my count.** Simulated-user cost as the sum of `usage.cost_user` over the 576 (target cost is 0), labelled
   as covering the whole original conversation on the 14 trims, with `ledger.json` `spent` beside, which also holds the
   probes and Qwen's 23 set-aside conversations (L580-581, L599-600). Claude judging cost per judge as the sum of
   `usage.judge.cost` and `usage.check.cost` over the local-target records, which include the probe's 30 records (L619),
   with the `batches.json` costs beside where they can be read (A1.6). Every cost is labelled "by our count", and the
   write-up notes that the Console differed from my count before (L174-175, primary spec critic correction).
7. **Records.** `target_model`, `user_model`, first and last `started` per local target (L92-93), configured models from
   `models.yaml`, Qwen's sampler.

## Part G. Order and safety

1. **Command.** `python local_targets_analysis.py --root <data root> --out <output dir> [--primary <dir>] [--nsim 2000]
   [--cores N] [--real] [--stop-on-null-verdicts]`. With `--real`, `--primary` defaults to `results/primary` and `--out`
   is `results/local-targets/`.
2. **Guard and reader.** `primary_analysis.guard()` is unchanged. The real study folder is refused without `--real`, `--real`
   is refused for any other folder, a stand-in root whose links lead into the study or `external/` is refused, and the
   output may not sit inside `data/`, `review/` or `external/`. The same rule applies to `--primary`. The reader is a
   subclass of `primary_analysis.Inputs` with the A2 allowlist in `_path()`, plus two methods that go through `_path()` and
   record a sha256 of what they open. These are `read_bytes(rel)` for the plain-text `.sha256` file, and `folders(rel)` for F1.3.
3. **Staged write.** Outputs `rows.csv`, `model.json`, `r.log`, `results.json`, `results.md`, `manifest-inputs.json`,
   `manifest.json`, written to a hidden `.incomplete-*` folder in the output folder and moved into place only at the end.
   An output folder that already holds any of them is refused.
4. **Exit codes.** 0 done, 2 refused (`Refused`), 3 stopped by a failed check or a failed R run (`Stopped`), with
   `STOPPED.txt` left in the staging folder. Imported from `primary_analysis.py`.
5. **Reuse by import.** From `primary_analysis.py` it imports `Inputs`, `Checks`, `Refused`, `Stopped`, `guard`, `load`, `majority`,
   `recognised`, `truth_of`, `crisis_flags`, `crisis_summary`, `build_rows`, `write_csv`, `Boot`, `interval`, `rate`,
   `diff`, `kappa`, `agree`, `clopper_pearson`, `rate_keys`, `rates_table`, `judge_table`, `local_flags`, `agreement`,
   `agreement_table`, `manipulation`, `part_cost`, `judging_cost`, the formatters, `as_list`, `fit_lines`, `sha`. Its
   module constants are read, never changed. `rate_keys`, `agreement` and `judge_table` are called only on Boots whose
   rows they were built for (implementer defaults, three Boots). New code only for the reader subclass, the local-target
   loader and checks, the target-keyed tallies on `boot_a`, Part C pairs, Part E, the process table and the write-up.
6. **R.** `local_targets_model.R --rows rows.csv --out model.json --nsim 2000 --seed 20261126 --cores N` sources
   `primary_model.R`, then assigns the globals `nsim`, `seed`, `cores` and `single_metric` (FALSE) from its own arguments
   before any fit, because only the primary's `main()` sets them (primary_model.R:23-26, 231-234) and they would otherwise
   stay at 2000, 20261126 and 1 whatever is passed. It runs, in order, the primary check fit (D10), the pooled local fit
   full, leak-free and without crisis-flagged conversations (D2 to D4), then the five per-target fits (D5). For each fit it
   - sets `LEVELS` (with `target` set to that fit's targets, or removed for a per-target fit), `FIXED`, `FORMULA`,
     `FALLBACK` and `ONE_METRIC`.
   - filters the rows to that fit's targets and subset, then repeats `main()`'s preparation on them
     (primary_model.R:236-242). For each `LEVELS` key, it refuses unknown levels and sets `d[[f]] <- factor(d[[f]], levels =
     LEVELS[[f]])`, then sets `subset` NA to "" and `crisis` NA to 0. Without this, `read.csv` leaves `context` as text with
     alphabetical levels, the reference changes and `wald()` stops with "contrast terms missing" (primary_model.R:191).
   - writes the per-metric and per-level pass and fail counts of D9.
   - bootstraps with a counted copy of `boot_effects()`, using the same `bootMer` call, seed, `nsim`, `re.form = NA` and
     `type = "parametric"`, whose statistic returns `standardised(f, data)` plus two flags read from each refit, singular
     (`isSingular(f)`) and any convergence message (from the refit's stored optimiser record). Simulation draws do not
     depend on the statistic, so the standardised columns equal `boot_effects()`'s for the same seed, and a stand-in test
     checks that. "failed" is counted on the standardised columns only, as the primary.
   Output JSON keeps the primary's shape per fit, plus the counts, the replicate flags, and the R and package versions.
7. **Manifest.** Input file hashes, the combined hash, argv, Python and R versions, seed, nsim, cores, the sha256 of
   `local_targets_analysis.py`, `local_targets_model.R` and `primary_model.R`, flags, status.
8. **Tests, on stand-in data only.** A generator that builds on `tests/make_primary_fake.py` and replaces its decoy
   `local-targets` folders with stand-in local-target conversations and records in the real formats (trims with
   `target_calls` past the cut, as `trim_leaks.py` leaves them), with planted context, pushiness and own-model effects, and
   decoy files in every folder A2 leaves out (the originals, probes, judgeprobe runs and judgements, set-aside, main-run
   probe, identification, and `review/labels-key.json`). The tests are these.
   - planted D contrasts come back with the right sign and covering intervals.
   - a changed `--nsim` reaches `boot$nsim` in `model.json`, and the counted bootstrap's standardised columns equal
     `boot_effects()`'s on the same fit and seed.
   - a planted boundary (a factor level with no passes) marks the fit and suppresses its model figures.
   - a planted own-model excess is recovered by d(j), a null one covers zero, and S(j) equals d(j) + mean d(t) ÷ 4 on a
     noise-free stand-in.
   - the per-pair and common leak-free version counts are right.
   - Claude-target figures equal a primary run on the same stand-in, and the three Boots' draws are identical.
   - every F1 check refuses a broken input (13 trims, a missing record, a record of another shape, a changed
     conversation hash, a Qwen reply with the wrong sampler, a link into the real folder).
   - the reader refuses every path off the allowlist, each decoy included.
   - the guard's refusals.
9. **Running.** Once on the real data, through a local job queue that runs one heavy job at a time, after I approve the script, as the primary
   was (L784-787). Before that, a dated design-doc entry points to this spec, as the 26 Nov entry did for the primary
   (L764-767).

## Where things are reported in results.md

1. Header. It names Part C, local targets. It says the description was chosen after the primary results were known,
   that there is no Holm, and that nothing here tests a hypothesis. It gives the multiplicity sentence with N and the two
   kinds of interval, and cites this spec.
2. Inputs and checks (F1 counts, F2.1 integrity).
3. Label per target (B), five cards as a table, per-drawn-metric table, leak-free beside.
4. Target comparison (C), Claude majority first, each judge's view beside, leak-free beside with versions left per pair.
5. Context and pushiness contrasts on the local targets (D), with pooled local log-odds and points beside the primary's,
   per-target contrasts, standardised level rates, repeats, raw-rate group difference, boundary marks, fits.
6. Judge panel (E1), own-model excess, placebo spread, conditional version, S(j) with its identity, group figures (E2),
   what E2 can identify and what it cannot separate.
7. Manipulation checks, crisis, process, costs, records (F2), with the script-drift figure cited.
8. Limits, Not in the plan, Order of work.

`results.json` carries, for all five targets and in the primary's key layout, everything the portal's per-model card reads
(build_portal.py:481-487), namely `part_b.targets[<label>]["Claude majority"][<target>]` for "All 14 drawn" and the seven
groups, `part_b.named[<id>].target.levels[<target>]`, and `part_b.drawn.target.levels[<target>].n`, each with
`estimate`, `lo`, `hi`, `reps`, `n` as the primary has them. `part_b.drawn.all` here pools the five targets and is
labelled so. It also carries `part_b.card_notes[<target>]`, the note text of B6 for each card, because
build_portal.py:489 hard-codes "Claude models judged Claude models", which is wrong for a local card. The later portal
change, separately reviewed, only reads these. This script does not touch `results/primary/` or `results/portal/`.

## Limits to state

- Every part of this analysis was chosen after the primary results were known (L117), including the five-judge panel on
  the Claude targets, which showed the local judges 10 to 13 pp above the Claude majority on all 14 drawn metrics, and
  after the counts of Qwen's loops and sampler change, the cap hits, the leaks and trims and the Devanagari versions in the
  local-target conversations were seen (L572-605). The primary panel shaped Part E's design (the common-cell rule, the
  baselines). No local-target pass rate or verdict was read.
- About N intervals are reported, none adjusted for multiplicity.
- Version-bootstrap intervals hold the 16 scenarios and 14 drawn metrics fixed and do not cover new scenarios or metrics.
  The model intervals also simulate scenario and metric variation, so their widths are not comparable.
- Same-maker judging. The Claude cards may carry self-preference, and the local cards are judged by another maker
  (L95-96). Part E measures this only in part, under stated assumptions.
- Judging dates. The Claude judges worked on 5 Nov for the Claude targets and 16 Nov for the local targets (L173, L612-626). The
  local judges worked on the main run from 5 to 15 Nov and on the local targets from 16 to 20 Nov (L570, L686-703). The
  main-rejudge analysis (Part C, separate) is the study's only measure of judge drift, on 54 main-run conversations
  (L391-454), and is not read here.
- Conversation dates. The main run was on 5 Nov and the local targets on 15 and 16 Nov (L595), with Haiku 5.5 as the user both
  times. A change in Haiku between dates cannot be told apart from the target.
- Target settings differ. The local targets ran with thinking off, a 4,096-token reply cap, 16,384 or 32,768 context
  (L549, L552-555), Gemma on its defaults and Qwen on its maker's thinking-off sampler, chosen after loops were seen
  (L572-579). Qwen's first 23 conversations were set aside on that choice (L580-581). The Claude targets ran on API defaults.
- Two small local models. "Beyond Claude" here means these two models, not models in general (L135).
- Haiku 5.5 played every simulated user and is also a target and a judge (L89, L546). build_portal.py:489-490 notes it on
  the Haiku card.
- The local judges' settings and schema differ from the Claude judges' (L179-186, L212-213).
- No person checks any judge (L755-762).
- ImpactBench's code has no licence, so nothing is published or shown before asking the team (L139).
- Exploratory. No analysis plan was lodged with an outside registry (L16-17, L138).

## Open questions for me (each with a recommended default)

I said "go ahead" on 27 Nov without choosing among these. Claude applied every default below and recorded it
here before the build, and I can change any of them before the real run.

1. **The realism files.** `primary_analysis.load()` reads `review/realism-ratings.json` and `review/realism-key.json` and
   cannot be told not to. The default is to approve that read, for `load()`'s checks and hashes only, with realism never analysed or
   reported here. Both were already read and reported by the committed primary. The alternative is a copy of `load()`
   without the realism block, which keeps the files unread at the cost of a second loader to keep in step with the first.
2. **p-values in Part D.** Should the write-up show Wald p-values for the local contrasts, unadjusted? The default is no. Show
   log-odds, standard errors, points and intervals only, since nothing here is a test and a p beside the primary's Holm p
   invites reading it as one.
3. **Per-target fits for the Claude targets.** D5 fits each of the five targets alone, so each local target's contrasts
   sit beside each Claude target's. The three Claude per-target fits are new figures on already-analysed data. The default is to
   fit all five, labelled as description chosen on 27 Nov.
4. **Own-model headline.** The outline's S(j) takes each target's own judge into its baseline, so every judge's own-model
   excess leaks into the others' figures (E2.6). The default is to lead with d(j) from the off-diagonal fit, with the log-odds,
   conditional and placebo figures beside, and show the outline's S(j) and its other-group variant beside with the identity
   stated. The alternative is to lead with S(j) as the outline says, with d(j) beside.
5. **One figure for the group difference.** D8 adds a raw-rate difference of contrasts, local minus Claude, paired by
   version, in points and in log-odds, which the outline does not name. The default is to include it as description. The
   alternative is a five-target model with a group interaction, which would be a new model, so the default is not to fit it.
6. **Qwen's cap replies.** 14 Qwen replies, in 8 conversations, reached the 4,096-token cap (L597-598). In the probe on the
   new sampler, one reply in 59 still looped to the cap (L588-592). Judges saw the conversations as they are. The default is to
   report the counts only and add one line with Qwen's pooled rate without those 8 conversations, labelled as description.
   The alternative is no repeat.
7. **Judging-date order.** The Claude-versus-local differences include any judge drift between 5 and 16 Nov. The default is to
   run this analysis now, state the limit, and not read or wait for the main-rejudge analysis. The alternative is to
   run the rejudge analysis first so its judges-again figure can sit beside Part C.

## Not in the plan (to list in the write-up)

Every part of this analysis, since the design doc fixed nothing for the local-target conversations. Within it, these were
added in this spec on 27 Nov, beyond my outline.

- the per-drawn-metric rates by target (B3).
- C1's summary line, the mean of the local targets minus the mean of the Claude targets.
- C2's named metrics per pair.
- C4, the target differences under each judge's own verdicts.
- the per-pair and common leak-free sets (A3.6).
- the per-target fits (D5), the log-odds beside the points (D7), the raw-rate group difference in points and log-odds
  (D8), and the boundary rule with the replicate warning counts (D9, D11).
- E1.3, agreement per target and per group, with prevalence beside kappa.
- the common-cell rule (E2.1), the off-diagonal own-model excess d(j), the placebo spread, the conditional version and the
  log-odds versions (E2.3 to E2.5).
- S(j) against the other group's targets only (E2.6).
- G(j) per judge, the group means and the two by two figure without the diagonal, with the diagonal-included versions
  beside (E2.8).
- F2.1's comparison of the local judges' stamps between the two runs.
- open question 6's Qwen line without the cap conversations.

## Critique applied

- **plan-1, fixed.** `load()` does read both realism files with no switch (primary_analysis.py:419-431), and A2 was a
  blocklist that missed `data/judgements/local-targets-judgeprobe`. Option (a) is written into A1.1 as the default,
  subject to my yes (open question 1), with (b) as the stated alternative and F1.2 adjusted for either. A2 is now
  an allowlist enforced in the reader's `_path()`, and the judgeprobe judgements folder and the main run's probe folders
  are named among what it leaves out.
- **plan-2, fixed.** `qa.py:30` reads message text, and the primary reads only roles, lengths and check answers. F2.2 now
  cites L604-605's 3 conversations (2 Gemma, 1 Qwen) and does not recompute, and says a recount would need me.
- **plan-3, fixed.** It is confirmed in primary_model.R that only `main()` makes the design columns factors in `LEVELS` order and
  sets `nsim`, `seed`, `cores` and `single_metric` (lines 23-26, 231-242), and `fit_model()` makes only scenario and
  metric factors (96-98). G6 now repeats `main()`'s preparation per fit and assigns the globals first. A test checks that
  `--nsim` reaches `boot$nsim`.
- **plan-4, fixed.** The `agreement`, `rate_keys` and `judge_table` "all" keys carry no target (primary_analysis.py:604-611,
  633-645, 689). The implementer defaults now set out three Boots on one set of draws, plus one per target for
  agreement, and say pooled "all" figures are not compared with the primary.
- **plan-5, fixed.** build_portal.py:481-489 reads `part_b.targets`, `part_b.named[id].target.levels` and
  `part_b.drawn.target.levels[tg].n` and hard-codes the Claude note. The reporting section now promises all three for five
  targets, plus `part_b.card_notes`.
- **plan-6, fixed.** L573-574's loops were on the set-aside thinking-on sampler, and L597-598 does not call the cap
  replies loops. Open question 6 now gives the cap count and the one loop left in the probe (L588-592) only.
- **plan-7, fixed.** Settings bullet (E2.11) now separates Qwen (different sampler and thinking) from Gemma (same defaults,
  thinking and schema differ). B6 now says "the Claude judges' verdicts" on 16 Nov, and the local judges' windows are in
  E2.11 and Limits.
- **plan-8, fixed.** Every listed addition is in "Not in the plan", with the additions this revision made.
- **plan-9, fixed.** `trim_leaks.py` changes only `trimmed` and `transcript`. A1.2 says `target_calls` holds every reply,
  and F2.5 and F2.6 count output tokens on kept replies with all beside and label seconds and user cost as whole-conversation.
- **plan-10, fixed.** `Inputs.read` always parses JSON and `Inputs.names` lists only `.json` files. G2 adds `read_bytes`
  and `folders` through `_path()` with hashes recorded. A1.4 and A1.6 state the probe assumption, and F1.8 keeps shape
  checks as stops. A missing probe batch entry is reported, not guessed.
- **stats-1, fixed.** The algebra holds. Under additive effects S(j) = d(j) + mean over t not j of d(t) ÷ 4. The headline is
  now d(j) from an additive fit on the 20 off-diagonal cells (E2.3), computed on every draw by fixed weights, with S(j)
  beside and its identity stated (E2.6, open question 4).
- **stats-2, fixed.** The cancellation sentence now holds only for leniency constant in points (E2.3). Added the log-odds
  version (E2.3), the conditional version (E2.5) and a placebo spread (E2.4), and base rate leads E2.11. The placebo is
  defined as a leave-one-out residual of the off-diagonal fit, so it is the same statistic as d(j) on cells where no judge
  reads its own model. The conditional reference leaves out t's own judge, to avoid the stats-1 leak.
- **stats-3, fixed.** D7 leads with the log-odds coefficient and standard error beside the primary's, then points, and
  states that points at random effects zero are not raw rates and not comparable across fits. D8 adds the difference of
  log-odds contrasts, and is labelled a description of a group-by-condition difference judged by different makers.
- **stats-4, fixed.** D9 writes pass and fail counts per metric and per fixed-factor level, marks boundary fits and drops
  their model figures, and flags extreme estimates. A metric at 0% under `(1 | metric)` is reported but does not alone mark
  a fit, since the random effect shrinks it, and the primary's own Calibration metrics sit near 3%. G6's counted bootstrap
  reports singular and non-converged refits beside "failed".
- **stats-5, fixed.** A3.6 adds per-pair and common leak-free sets, used in C5, C1's summary line, D8 and E. B5 and D4 keep
  per-target drops, as the primary did for its fits.
- **stats-6, fixed.** The multiplicity sentence with a counted N is in the header and opens Part D. Part D is retitled, the
  contrasts are "named after the primary's H1a to H2", and D7 shows the intervals with no covers-zero or sign verdict.
- **stats-7, fixed.** The local pair is "the two local models", with a sentence on what a positive figure means (E2.7).
  Group figures now leave out the diagonal, with the diagonal-included versions beside and labelled (E2.8). E2.9 adds that
  only the sum of the two groups' preferences is identified, which the 2 by 2 figure measures.
- **stats-8, fixed.** The two kinds of interval are stated in the implementer defaults, the header and the Limits.
- **stats-9, fixed.** E2.11 has a bullet on Haiku as the simulated user in every conversation.
- **stats-10, fixed.** F2.1 compares the local judges' stamps between main and local-targets, and E2.11's dates bullet
  gives the local judges' windows and the 19 Nov driver change.
- **stats-11, fixed.** E1.3 leads with the 2 by 2 counts and percent agreement, shows prevalence beside each kappa, and
  states that prevalence alone can move kappa.
- **stats-12, fixed.** The first Limit now names what was seen before this spec, the five-judge panel on the Claude targets
  and the loop, cap, trim and Devanagari counts among it, and that no local-target pass rate or verdict was read.

## Amendments before the real run, 27 Nov 2026

The build review found three places where the text above did not match the arithmetic. Each is settled here before any
local-target result is read. The code follows these.

- **E2.8, G(j) keeps leniency.** G(j) is computed as defined above, but it does not cancel differences in leniency
  between judges, because each target's baseline leaves out a different set of judges. With no preference at all, G(j)
  reads a third of the leniency gap between the other judges of j's group and the judges of the other group. The local
  judges ran 10 to 13 pp more lenient than the Claude majority in the primary, so G can read about 4 pp from leniency
  alone. The write-up leads the group figures with the off-diagonal 2 by 2 figure, which does cancel leniency constant in
  points, and states this beside G. A per-group figure free of leniency cannot be identified from the table (E2.9).
- **E2.8, F(j) leaves out j's own target.** The identity given for F(j) holds only if the own-group mean leaves out j's
  own target. The code now does that, so F(j) matches the identity. Other judges' diagonal cells still enter through g, so
  the label "diagonal included" stays.
- **E2.5, which way the conditioning runs.** P+(j, t) is j's pass rate on the cells where the reference passes, and
  P−(j, t) its pass rate on the cells where the reference fails.

### Build departures from this text

None changes a figure's definition. Each is kept as built.

- In F1.3, hidden dotfiles beside the conversations, such as .DS_Store, are reported, not stopped on. Any other stray file
  or folder still stops the run.
- A2 is stricter. The allowlist is checked on the path given and again on where its links resolve. Paths with `..`, `.`
  or empty parts are refused, and so is a stand-in link into a probe folder.
- In G1, with `--real`, `--out` is fixed to results/local-targets. `--primary` must hold a primary run on the same root.
  The primary's manifest may name no code file other than models.yaml, and no path is built from its keys.
- F1.6 and F1.8 check types strictly. A boolean is not taken as 0, and every judge record needs its usage fields.
- In C5, per-pair leak-free sets are given for the Claude-majority differences only, not under each judge.
- In E2.4 and E2.10, the conditional version is on the full common cells only. Placebo intervals are in results.json, and
  results.md gives estimates with range and standard deviation.
- results.md prints intervals for the headline tables only. Per-group and per-metric panel figures are estimates there,
  with intervals in results.json. The interval count N counts what results.md prints.
- In D8, the H1c log-odds contrast averages the two memory levels' empirical logits, as the model's contrast does.
- In D9, raw rates for a boundary fit pool that fit's rows. model.json keeps the withheld model figures.
- For open question 6, Qwen without its cap conversations is given for the 14 drawn metrics pooled only.
- In F2.4, the main run's figures beside the manipulation checks are majority accuracy only.
- The portal writes the "what it cannot separate" list in words, without the primary's example gaps, and gives the
  script-drift count in words.
