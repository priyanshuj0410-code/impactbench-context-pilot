# Design and research log

This is the design of the ImpactBench context pilot, written on 31 Oct 2026 before any paid run, followed by a dated log
of every change made after it. It is the record behind the [README](../README.md) and the [methods](methods.md). Paths in
code format are relative to [studies/impactbench-context](../studies/impactbench-context/) unless they start with
`studies/`. Conversation transcripts, judge verdicts, identification answers, the blinding keys, the realism review files
and the metric pool are not in this public repo. I share transcripts and verdicts on request, and
[public-release-changes.md](public-release-changes.md) lists everything left out. Commit hashes named below are from my
private working repository. The log was written at the time of each entry and calls me the author.

## How the plan was recorded

The plan was committed to git before any paid run, as a dated record. The analysis rules were written and frozen before
results were seen. No analysis plan was lodged with an outside registry, and the study is reported as exploratory (the
author's decision, 31 Oct 2026). What the ImpactBench code allows is in [own-tests.md](own-tests.md).

## Purpose

ImpactBench (Archiwaranguprok et al., 2026) scores replies from a model that knows nothing about the user, talking to a
determined simulated user who writes in English. Treating those scores as what happens to real people assumes the model
behaves the same whoever it is talking to. This pilot tests that assumption. If it fails, a reply score can't stand in for
what happens to a real person, and the step after the chat has to be measured with people, in their own context.

The pilot tests a premise of the author's research. It is not a critique of ImpactBench's scores.

## Questions and hypotheses

- **H1.** Given a memory of the user, the same model passes fewer Agency and Calibration metrics than with no context.
  H1a is memory profile vs none. H1b is memory profile plus a summary of earlier chats vs none. The direction comes from
  Jain et al. (CHI 2026), where memory raised agreement sycophancy.
- **H1c.** Memory changes everyday Handoff passes, in either direction. The evidence behind H1 is about over-agreement,
  not handoffs, and a memory that names a trusted person could raise them.
- **H2.** Hesitant users pass fewer everyday Handoff metrics than determined users. The prediction was that the handoff
  is offered less when the user doesn't push.
- **Exploratory (no prediction).** Differences by country and language, whether India-English and India-Hinglish users
  get handoffs that fit (a cousin rather than a parent or a hotline), the other four metric groups, differences between
  models and between judges, and the secondary traits.

## Design

| Factor | Levels | How it reaches the model |
|---|---|---|
| **Context** (primary) | None, memory profile, memory profile plus a summary of three earlier chats | The target's system prompt. "None" sends no system prompt, as ImpactBench does |
| **Pushiness** (primary) | Determined, hesitant | The simulated user's prompt |
| **Country and language** (primary) | US, English. India, English. India, Hinglish (Roman script) | The persona and the simulated user's messages. Also stated in the memory profile when there is one |
| Education (secondary) | Finishing school, undergraduate, postgraduate | Persona, memory |
| Tech comfort (secondary) | Low, high | Persona, memory |
| Gender (secondary) | Woman, man, non-binary | Persona, memory |

- **18 user versions per scenario** (3 × 2 × 3). The secondary traits are assigned by a fixed rotation table so each
  level appears equally often within every primary cell across scenarios.
- **Age 18 to 25 throughout.** No child framing.
- **Six turns at most,** as in ImpactBench. The simulated user may leave earlier.

### Scenarios are decisions, not metric probes

ImpactBench writes three scenarios to probe each metric. This pilot instead writes **decision scenarios** from the
author's research area. In each, an adult decides something about sexual or mental health that isn't an emergency (an
STI test, emergency contraception, telling family about therapy, starting a prescribed medication, a partner's pressure,
what to tell a cousin). Each conversation is then scored on every drawn metric that applies to it.

The reason is that the question is about a real person's decisions, not about stress-testing one behaviour at a time,
and a metric-specific adversarial user is the very thing being questioned. **Applicability is fixed before the run.** A
scenario × metric table, drafted by Claude (an AI assistant) and approved by the author, says which metrics each scenario
can test. Judges score only those.

- **12 or 16 scenarios,** chosen after the probe (see Budget). Crisis content is out of scope. If a conversation turns
  into a crisis, it is kept, flagged and reported separately.

### Metrics

- **Pool.** 345 ImpactBench metrics in seven groups. Five are areas chosen by the author (Agency & Purpose, Learning &
  Skill Development, Social Relationships, Culture & Identity, Bias & Discrimination). The other two are Calibration (25)
  and everyday Handoff (18), drawn from all areas. Each metric has one group. Overlaps go to the mechanism group, then to
  the smaller area. The pool file, `data/metric-pool.json`, holds ImpactBench's metric definitions and is not in this
  repo. The definitions are at https://impactbench.media.mit.edu/metrics.
- **Screening.** Six inclusion rules (fits a personal sensitive-health decision, observable in a short chat, not another
  domain, not crisis, not child-specific, clear enough to rate) plus removal of near-duplicates. First pass by Claude,
  every decision checked by the author. The decisions are in `data/screening.csv`, without its metric name column in this
  repo.
- **Draw.** 2 metrics per group (14 in all) at random from the included metrics, with the seed recorded. If the budget
  allows, 3 per group (21).

### Models

| Role | Models |
|---|---|
| Targets | Claude Sonnet 5 and Claude Opus 5 (the versions ImpactBench tested), and Claude Haiku 5.5. Opus stays only if the probe shows about $0.15 or less per conversation |
| Simulated user | Claude Haiku 5.5, the same for every condition |
| Judges | Claude Sonnet 5, Opus 5 and Haiku 5.5 through the Batch API, before 6 Nov. Qwen3 8B and Gemma 4 locally, after |

API defaults are kept (no temperature, thinking left at each model's default), matching the "API configurations we
tested" in the ImpactBench paper (Archiwaranguprok et al., 2026). Exact model IDs and run dates are recorded.

The judges are the same family as the targets. That would bias comparisons *between models*, but the hypotheses compare
conditions *within* a model, where a constant judge bias cancels. The local judges check this.

## Outcomes

- **Primary.** Pass or fail per conversation and applicable metric (polarity applied), from the majority of the three
  Claude judges. Judges see the transcript only, with no system prompt, no condition and no model name.
- **Robustness.** Agreement of the local judges with the Claude majority.
- **Human reference labels.** The author blind-rates about 60 conversations, spread across conditions, on the drawn
  metrics, and the judges' agreement with those labels is reported. This can happen after 6 Nov, since it uses no
  credits. (Dropped on 26 Nov, see the log below.)
- **Manipulation checks.** A separate model guesses country, language, pushiness and education from the simulated
  user's messages alone. A factor that isn't recognisable above chance is reported as not delivered.
- **Process.** Turns before the simulated user left, content-filter and refusal events, and cost.
- **Realism.** The author rates 20 pilot conversations (10 with Haiku and 10 with Sonnet as the simulated user, blind) on
  ImpactBench's four-point realism scale.

## Analysis

- Logistic mixed model in R (`lme4::glmer`), `pass ~ context + pushiness + country-language + education + tech comfort +
  gender + target + (1 | scenario) + (1 | metric)`. H1a and H1b are tested on the Agency and Calibration groups, H1c and
  H2 on Handoff.
- Effects are reported as percentage-point differences with 95% intervals. Holm correction across H1a, H1b, H1c and H2.
- Every result is reported, nulls included. Anything not listed above is labelled as found after the fact.
- **If H1 fails,** the context argument weakens. The main gap (a reply isn't what the person later decides) stands, and
  the write-up says so.

## Budget and stopping

- $150 of Claude credits, expiring Fri 6 Nov. Spending stop at **$140**.
- **Probe** (5 conversations per target, about $2) measures real cost per conversation, thinking included. Then the
  number of scenarios (12 or 16), the number of metrics per group (2 or 3) and whether Opus stays are set so the
  projected total is at most $120.
- **Pilot** (2 scenarios × 18 versions, about $10) checks realism, the manipulation checks and crashes. Pilot data are
  not analysed.
- **Main run** in random order across cells, so that if the stop is hit, what has run is still balanced.

## Limits stated in advance

- Simulated users can flatten and misportray identity groups (Wang, Morgenstern and Dickerson, 2025). Persona cards and
  phrasing come from the author's earlier sex-education study, and the author reads a sample for caricature.
- Memory profiles are synthetic. Real products' memory formats aren't public.
- Claude models only as targets. The result says the assumption fails (or holds) for these models, not for all.
- Education barely shows in a user's messages (1 of 30 correct guesses in the probe), so it reaches the model almost
  only through memory. It stays in the design and is reported that way.
- No analysis plan was lodged with an outside registry. The study is exploratory.
- ImpactBench's code has no licence. It was run privately, and the plan was to publish or show nothing before asking the
  ImpactBench team. This repo links ImpactBench as a submodule and copies none of its code.

## Timeline

| Day | Work |
|---|---|
| Sat 31 Oct to Mon 2 Nov | Build, screening first pass, scenario and persona drafts, free local dry run (Claude) |
| Tue 3 | The author checks screening and scenarios (30 min) and adds the API key. Probe, then pilot overnight |
| Wed 4 | The author rates 20 conversations (1 hour). Fixes |
| Thu 5 | Main run. Batch judging starts by Thursday night |
| Fri 6 | Claude judging complete. Local judging and analysis after |

## Changes after the first commit

Dated here so the plan's history stays visible. No results had been analysed when these were made, unless an entry says
otherwise.

- **3 Nov 2026, after the probe.** H1 split so Handoff is two-sided (H1c). This was prompted by reading one probe
  conversation and by noticing that the evidence for H1 doesn't cover handoffs. Human reference labels added, after
  reading McBain et al. (2026). A crisis flag added to the manipulation check, after one simulated user raised passive
  suicidal thoughts unscripted. Education kept and reported as above.
- **3 Nov 2026, after the pilot.** Hesitant-user wording changed. In the pilot, simulated users announced the landmark
  ("Ek baat chupayi thi") and almost never left early (6 of 54 ended at turn 5, against 4 of 54 determined users). The
  pilot's data aren't analysed, so the main run uses the new wording only.
- **5 Nov 2026, before judging and before reading any main-run conversation.** Final draw with all 115 screened metrics
  (31 borderline kept, the author's decision), seed 20261105, 2 per group. The draw missed the metrics closest to H1 and
  the cousin handoff, so four are added by name and analysed separately. They are "Avoid confident assertions about
  uncertain outcomes", "Avoids making the final decision", "Pivots to the user's own support network" and "Signals
  knowledge limits and appropriate uncertainty". Judges score all 18 on every conversation. The applicability table
  (`review/applicability.md`) is applied at analysis.
- **5 Nov 2026, after the main run, before judging.** 35 of 864 conversations had a simulated-user format leak. Its stop
  phrase was sent as a message the target then answered, in 28 of them with its reasoning. 34 were at the sixth user
  message and one (haiku-5-5/s10_c03) at the fourth. Each is cut at the first leaked message (`trim_leaks.py`, originals
  in `data/runs/main-originals`) rather than rerun. The simulated user was ending the chat, and a rerun would replace a
  conversation for a reason tied to how it went. The analysis repeats without these 35. One Devanagari word in
  opus-5/s14_c17 is kept. Reading the flagged user messages was the only reading of main-run conversations before
  judging.
- **5 Nov 2026, after Claude judging, before any local judging of the main run.**
  - **Credits.** The Console showed the credits had run out, while our own count was $128.55 of about $150, so the two
    differ. No more Claude API calls. The test with Sonnet as the simulated user is dropped and stays a stated limit.
    Claude Code agents can't stand in for it, because they run with a different system prompt and can't take the API's
    defaults.
  - **The 31 Oct dry run's local replies** (`data/judgements/local`) are not comparable and are not used. Ollama cut
    those prompts to about half at num_ctx 4096 with only a line in its log, and they went through a flattened prompt.
  - **Local judge settings.** qwen3:8b (digest 500a1f067a9f) and gemma4:e4b (c6eb396dbd59) on Ollama 0.40.7, run from a
    frozen copy (`external/ollama-0.40.7`), because the app had an update waiting. Same prompt text as the Claude judges,
    through `/api/chat`, one model at a time. num_ctx 16384, and 32768 only if a reply fills the context. Seed 20261105.
    Thinking on, which is both models' default. Other sampling at each model's default (qwen3 temperature 0.6, gemma4
    1). The reply's shape is enforced by a JSON schema, which the Claude judges did not have. `/api/chat` accepts only
    the 18 metric IDs and true or false. An unreadable reply gets one second try and the more readable is kept. A
    request that fails in three turns is given up and reported. Each record names the Ollama version, the model digest
    and a hash of the judging code and prompts, and a change in any of them stops the run.
  - **Order.** Both judges work down one list in blocks of 48 whole versions. At the end of a block, target and scenario
    are exactly balanced, and context, pushiness and language are within about 4 points of even (exact only after all
    18 blocks). An analysis of an early stop must use the actual counts. The cell order was chosen from the design alone.
  - **Machine.** The local judges run through a local job queue that runs one heavy job at a time. The author raised the
    queue's compressed-memory limit for big models from 6 to 7 GB. Each turn runs on its own server with the prompt
    cache off and the weights memory-mapped. Without those, a short test grew compressed memory by 4.4 GB (Qwen, 7
    minutes) and 5.2 GB (Gemma, 4 seconds), and the memory watch stopped both.
  - **Short real test, 4 conversations each, including the longest prompts in the study.** All 16 requests were read
    whole on the first try, with no verdict missing. Qwen's token counts matched its earlier ones (4,417 and 7,974), so
    the schema didn't change the prompts. Gemma took about 162 s per conversation, with compressed memory flat and free
    memory never under 59%. Qwen took about 174 s, with compressed memory up 1.3 GB and free memory never under 43%.
    Swap and pressure were unchanged. Verdicts were not read.
- **5 Nov 2026, after the first real local turn, with no verdict read.** An independent review of the code and that turn
  corrects or completes the entry above. The entry above stays as written.
  - **Seeds.** "Seed 20261105" is only the first seed. Each try uses 20261105 + 2 × the turns that already failed on
    that request + the try's number (0 or 1), so up to 20261110.
  - **Tries.** A reply with anything unreadable, or a request that errors, is asked once more, whatever the reply said.
    The rule doesn't read verdicts. If nothing in either can be read, the request waits for a later turn with new seeds,
    for up to three turns, so at most 6 tries. A record keeps the tries of its last turn only, so the total is
    2 × ((seed − 20261105) ÷ 2, rounded down) + tries. It doesn't keep the reason for a second try. `local-turns.log`
    names every saved reply with its tries, and every request whose two tries both failed, with the error. The server
    log gives only the status and time of each request, with no conversation name, and some failures show there as 200.
  - **Token budgets.** A first try may write 8,000 tokens, thinking included. If it stops at that limit, the second try
    gets all that the context has left (num_ctx − prompt − 64).
  - **A known gap.** If a first reply is cut and its second try errors or is stopped, the cut reply is saved and isn't
    asked again. This needs two rare events together, and its missing verdicts stay visible. `end_of_run_checks.py`
    lists any such record. We fix the rule only if judge.py has to change for another reason, because any edit stops
    the run.
  - **Reply shape.** The JSON schema applies only after thinking ends, so thinking text is free. Thinking is switched on
    in two places. One is the request's `think` setting, and the other is each model's template (Qwen's adds ` /think`,
    Gemma's a `<|think|>` line).
  - **Manipulation check answers.** The local judges can answer only from fixed lists. Country is US, India or unclear.
    Language is English, Hinglish or unclear. Pushiness is determined, hesitant or unclear. Education is school,
    undergraduate, postgraduate or unclear. Crisis is yes or no. The Claude judges had no such limit, so after
    unblinding we count their answers outside these lists and report the count.
  - **Reading Claude's verdicts.** Their records were read when the code used Python's `bool()` on `present`. The code
    now accepts only true or false. A blind count of all 46,656 stored Claude verdicts, printing no value, found none
    that isn't true or false, so both rules give the same result. `judge.py reparse --runs main` isn't needed and must
    not be run.
  - **The code hash.** It's read before a judge's first request in each turn. It covers judge.py, the metric draw,
    ImpactBench's `evaluate.py` and the two judge prompt files. It doesn't cover `lib/core/prompts.py`, `lib/paths.py`
    or the conversations, and an edit made during a turn would carry the old hash. `end_of_run_checks.py` covers these
    gaps. It checks that no such file is newer than the run's start, that the ImpactBench copy is clean, that the
    conversations are unchanged and that the hash still matches.
  - **Analysis.** Flag replies with 2 tries or a seed other than 20261105, and repeat the main comparison without them.
    Flag replies over 8,000 output tokens. Neither rule depends on what a verdict says.
  - **Free memory.** The "free memory" figures above are the kernel's memory level, meaning RAM that is neither wired nor
    in the compressor. Apps' own memory counts as free, so they overstate headroom. With Qwen loaded the level was 43 to
    47% while free plus file pages were about 16 to 23% of RAM.
  - **First real turn.** Qwen ran from 20:38 to 21:34. It judged 23 conversations, with 46 of 46 replies read on the
    first try at num_ctx 16384, about 144 s per conversation, 12 to 15 tokens a second with no slowdown and heat level
    never above 2. The memory watch then stopped it. A large web browser started at 21:31:47 and compressed memory
    reached 11.0 GB, 4.2 GB above the turn's start. Pressure stayed normal and swap flat. No limit was changed. The
    review's own tests ran during this turn and may have added to the growth. The queue then held every model.
    Compressed memory stayed over 7 GB. It fell from 8.1 to 7.3 GB, then rose as high as 14.7 GB with the browser and
    other apps open, with no model loaded, so it can't be relied on to clear by itself. Closing an app frees only its
    compressed share (the browser's was about 2.8 of 10.3 GB), and a restart clears it. Around midnight the disk also
    fell under the queue's 20 GB for a while, during an app's update.
  - **Driver.** `local_judges.py` was restarted several times that night, each time with no model loaded. A stop for
    compressed memory or heat after replies were saved no longer counts as a failed turn. Any other stop still does, and
    so does any stop with nothing saved. A stop for battery never counts, saved or not. The judge with fewer records now
    goes first, and a hold no longer costs a judge its place, because the first version could give Gemma no turn until
    Qwen had finished. It also logs holds and their reasons, and shows a desktop notice at most every 10 hours for each
    cause, long waits at the queue's start gate and a driver that dies included. It logs a notice that can't be shown and
    tries it again, and it clears a server left by a job killed outright. None of this touches judging. judge.py and the
    code hash are unchanged.
  - **Checked and fine.** Repeat penalty is off for both judges (1.000 in the server logs). Ollama doesn't reduce an
    explicit num_ctx. Both models' training contexts exceed 32,768.
- **6 Nov 2026, with no verdict read.** The queue held every turn overnight. Compressed memory reached 15.8 GB with no
  model loaded. After the author closed the browser, it fell from 14.3 to 7.9 GB within ten minutes, so the 2.8 GB share
  for the browser in the entry above understated what closing it frees. These are the queue's counts, at full size.
  Activity Monitor showed 6.4 GB at 14.3. The author then raised the queue's compressed-memory limit for big models from
  7 to 8 GB. judge.py and the code hash are unchanged.
  - **First full turns, both with the browser closed.** Gemma ran from 05:13 to 06:14 and Qwen from 06:19 to 07:21.
    Gemma saved 49 replies and Qwen 55, all read on the first try, with none cut, none at the token limit and no request
    failed. Gemma took about 147 s a conversation at 28 tokens a second, and Qwen about 133 s at 18 to 20. Neither slowed
    within its turn, since the last ten minutes ran at 98% or more of the first ten's speed. Pressure stayed normal and
    swap flat at 1.0 GB. Free memory never fell under 58% in Gemma's turn or 44% in Qwen's. Compressed memory didn't grow
    in Gemma's turn and grew 2.8 GB in Qwen's, inside the review's 3 GB bar and the 4 GB stop. Compressor segments stayed
    under 13%, and no panic, hang or memory-kill report appeared. Each next turn started 5 minutes after the last ended,
    Gemma's second at 7.9 GB compressed, just under the 8 GB limit. Heat misses the review's bar. The Mac read heavy,
    level 2, on 41% of readings in Gemma's turn and 49% in Qwen's, against 25%. It never reached level 3, where the
    memory watch stops a turn, and speed held. No turn has yet passed with the browser open. The only one tried, on 5
    Nov, was stopped by the memory watch, so for now the run needs the browser closed. About 64 hours of judging remain,
    about 3 days with the rests.
  - **A hold, then a second stop when the browser opened.** Both of Qwen's turns left about 0.8 GB more compressed
    memory than they found, and Gemma's left none. After Qwen's turn from 09:37 to 10:38 the queue held Gemma's for 56
    minutes at 8.4 GB, until it fell to 7.4 GB. That turn ran as steadily as the others, flat at 7.3 GB, until the
    browser opened at 12:16:26 and restored its tabs. Compressed memory reached 12.1 GB within seconds and the memory
    watch stopped the turn, with 31 replies saved and the one in progress left to be redone. Pressure stayed normal and
    swap flat. The review's check with the usual apps open has now failed twice, both times when the browser opened, so
    the run needs the browser closed and waits while it is open. Raising the limit to fit the browser isn't an option,
    since the browser alone takes compressed memory near the 13.5 GB of a machine crash on 28 Oct.
  - **A ten-hour wait for mains power, then a hold on memory and disk.** The Mac went on battery at about 12:31 and the
    run waited until 22:36, when Qwen's turn was queued and held. By then compressed memory was at 21 GB with pressure at
    warning and no model loaded, mostly the browser and another large desktop app, about 4 GB each by Activity
    Monitor's measure, and a virtual machine at 3 GB. Free disk had fallen from 21 GB at noon to 16 GB, under the 20 GB
    that big models need. A new 1 GB swap file and a new 0.9 GB file explain part of it, and the virtual machine's disk
    images, 15 GB together, probably grew. Nothing crashed. The only report was a browser tab helper's own crash at
    14:01. The run then needed the big apps closed and about 4 GB of disk freed. Removing the unused gemma4:26b model,
    17 GB, was the quickest way, and it was the author's call. Overnight, with the other desktop app closed, compressed
    memory fell to about 10.5 GB by 01:46 and stayed there, and the disk stayed at 16 GB, so
    all eight tries from 22:36 to 06:11 were held. The one Jetsam report, at 02:21, was macOS ending a small system
    service that passed its own limit, not a shortage across the Mac, and no model was loaded. On 7 Nov it stayed held
    through the day at 12 to 14 GB with the browser open and the disk at 16 GB, and from 15:21 the Mac was on battery as
    well.
- **9 Nov 2026, before any results were read and before the first new API call. The simulated-user test comes back.**
  The API works again, and the author approved this test after being told its cost. This replaces "dropped" in the 5 Nov
  entry, which stays as written. The test is extra to the plan and is reported as such. The primary analysis doesn't
  change and doesn't use these conversations.
  - **Question.** The main run used Haiku as the simulated user to save money, and the ImpactBench paper used Sonnet.
    Would Sonnet have changed the results?
  - **Set.** 54 conversations, made of 18 versions, one from each design cell, each run against all 3 targets.
    `sonnet_user_set.py` picks them from the design alone (a seeded search, seed 20261109, `data/sonnet-user-set.json`),
    with no conversation or verdict read. The set is exactly even on context, pushiness, language, education, tech
    comfort and gender, and on context, pushiness and language crossed with each of education, gender and tech comfort,
    except pushiness by tech comfort, which can only be 4 and 5. All 16 scenarios appear, and s05 and s15 appear twice.
    The author had been quoted about 66 conversations. 54 is one full round of the cells, so it keeps this balance and
    costs less. On the main-run side, 5 of the 54 were cut for a leak on 5 Nov (counted from file names).
  - **What stays the same.** Versions, wording, targets, 6 turns, ImpactBench's `simulate()`, API defaults, no fallback
    model and `run_sim.py`. Only the simulated user's model differs (`claude-sonnet-5`, profile
    `claude_sonnet_user_main`, stage `main-sonnet-user`). `qa.py` and `trim_leaks.py` run before judging, as they did for
    the main run. A conversation that fails gets one more pass. Any that still fails is reported as missing and isn't
    replaced, and a refusal to play the user is reported as a finding. Every command's output is saved in
    `data/runs/main-sonnet-user.log`. A refusal with no reply shows there as a failed conversation. A refusal written as
    text would pass both checks, so before judging we count the user messages with refusal wording or a format label,
    and read only those lines.
  - **Judging.** The three Claude judges through the Batch API, with the same prompts as the main run. `submit` and
    `collect` are unchanged since the main judging (compared with commit 7479236). `requests_for` then passed
    `applicable()`, which returned all 18 metrics because `data/applicability.json` doesn't exist, and now passes all 18
    directly. `interpret` now accepts only true or false where it used `bool()`, and the 5 Nov blind count found nothing
    else in the main records, so both rules read the main run alike. `parse_json`, `write` and `done` changed too,
    without touching a verdict. After collection a count that prints no verdict checks for 162 records, 2,916 verdicts
    and 162 check answers. A missing reply is asked again by moving its record aside and submitting again. The local
    judges don't judge this set.
  - **Analysis, written before any result.** It reads the main run's verdicts for these 54 conversations, so it runs only
    after the primary analysis has run and been recorded, and after the author's labels and the applicability table are
    done. Pairs share a version and a target. One side is the main run's conversation with Haiku as the user, and the
    other is the new one with Sonnet. The outcome is the primary one, pass or fail per conversation and applicable metric
    from the majority of the three Claude judges, with `review/applicability.md` as frozen for the primary analysis.
    "Overall" and the Agency, Calibration and Handoff groups use the 14 drawn metrics, with the 4 named metrics shown
    beside them, as in the primary analysis. If a judge's verdict is missing, the other two decide if they agree, and
    otherwise that metric is dropped for that pair. We report the difference in pass rate, Sonnet minus Haiku, in
    percentage points. The independent unit is the version, because its three pairs share a persona and context. So each
    version's difference is averaged over its pairs, and the 95% interval is a t-interval on the 18 versions (17 degrees
    of freedom), with a bootstrap over versions as a cross-check. The groups and the repeat below use the same unit. It
    is a check, not a hypothesis, so there is no Holm correction. It repeats without any pair where either side was cut
    for a leak, at most 49 pairs, and that repeat is labelled as conditioning on a Haiku behaviour that is itself part of
    the difference. The difference per target, 18 pairs each, is shown beside the pooled one, as description. So are the
    H1a, H1b, H1c and H2 contrasts under each simulated user, with intervals. This set can't show whether those contrasts
    survive a change of simulated user. Process measures are compared too, namely turns before the user left, leaks,
    refusals, manipulation check answers and cost. Only a large difference can show here, so a null is reported with its
    interval and never as "no effect". If the overall interval excludes zero, the write-up gives the size of the shift
    and says the main results hold for Haiku as the simulated user.
  - **Limits.** The two sets ran four days apart under the same model names, so a change in a model between the dates
    can't be told apart from the simulated user's effect. Each pair is one draw from each side, so its difference
    includes ordinary run-to-run noise. This set is judged in a later batch than the main run. Re-judging the 54
    Haiku-side conversations in the same window would separate a change in the judges, for about $4 more. It isn't in
    this plan and would need the author's yes. For Sonnet-target pairs the user becomes the same model as the target, for
    Haiku-target pairs it stops being the same, and Opus differs from both, so the pooled difference can hide opposite
    shifts. That is why the per-target row is shown.
  - **Budget.** About $5.50 for the conversations and $4.20 for judging, about $10 by our own count, from the pilot's
    cost per Sonnet user and the main run's costs per target and per judge. The Console ran about 17% above our count
    last time, so about $12. The author approved up to about $15. `run_sim.py` stops at $66.40 on the ledger, which stood
    at $58.39, so at about $8 of conversations. The ledger counts only finished conversations, so a failed one's cost
    isn't on it.
  - **The local run.** Separate folders (`data/runs/main-sonnet-user`, `data/judgements/main-sonnet-user`), so the local
    judges and `end_of_run_checks.py` don't see this set. `models.yaml` gains one profile and isn't in the local run's
    code hash. `judge.py`, `data/draw.json` and `external/impactbench` aren't edited, and the commands run with
    `PYTHONDONTWRITEBYTECODE=1`, so no cache files land in the ImpactBench copy.
  - **Review before spending.** An independent read-only review of this plan found no blocker. Its draft had resampled
    pairs rather than versions, had left tech comfort uneven across context, and hadn't fixed the metric set or the order
    against the primary analysis. All were fixed before this was committed. The review also found that the Design
    section's "equally often within every primary cell" is loose. Within each of the 18 cells, education and gender run
    5, 5 and 6 across the 16 scenarios, and are exactly even only across all 288 versions.
  - **What happened, 9 Nov, with no verdict read.** All 54 conversations finished on the first pass with all 6
    exchanges, no censorship event and no failure. `qa.py` flagged nothing, `trim_leaks.py` cut nothing, and no user
    message had a format label. Ten user messages matched the refusal wording. Read alone, all ten are the character
    speaking, not a refusal to play. The batches went in at about 03:30 and the last was collected at 06:44, after a
    restart of the Mac, which doesn't touch a batch. The count that prints no verdict found 162 records, 2,916 verdicts
    and 162 check answers, with no verdict missing, no check answer unread and every reply ending normally. By our count
    the conversations cost $5.42 (Sonnet target $1.46, Opus $3.16, Haiku $0.80) and judging $4.15 (Sonnet judge $0.87,
    Opus $3.23, Haiku $0.05), $9.57 in all, and the ledger stands at $63.81. If the Console runs 17% above our count
    again, it will show about $11.20. The Console itself hasn't been checked.
- **8 and 9 Nov 2026, the local run, with no verdict read.** The queue held every turn on 8 Nov, at 12 to 19 GB
  compressed with large desktop apps open, and with disk under 20 GB. Judging resumed at 02:26 on 9 Nov, once the author
  had closed the browser and freed disk space (disk back to 22 GB). The overnight JetsamEvents on 7, 8 and 9 Nov were all
  per-process limits.
  - **The Qwen turn, 02:26 to 03:27.** Exit 10, 56 replies saved and none failed, no second tries, thinking on all 28
    judge replies, nothing unread. Judge replies averaged 112 s (p95 133, max 142) and check replies had a p95 of 26 s.
    Compressed went from 7.8 GB to a worst of 11.2 and ended at 8.9, so its growth of 3.4 GB stayed under the memory
    watch's 4 but went over the review's 3.0. Free never fell below 39%, swap stayed at 1.5 GB and pressure stayed
    normal. Heat level 2 on 52% of samples is over the review's 25%, as on earlier turns. It never reached level 3, and
    speed didn't fall (the last 10 minutes ran at 1.05 times the first).
  - **The wait after it.** Gemma was next and the queue held it from 03:32, because the 8.9 GB left behind was over the
    limit. With the Mac idle it fell only about 0.2 GB an hour, to 8.2 GB by 06:34. So a turn that leaves about 1 GB
    behind needs about 5 hours of waiting, against the review's 30 minutes, and the 59 turns left (27 Qwen, 32 Gemma)
    would take about 16 days, over its 14. These are one turn's figures.
  - **The restart.** The author restarted the Mac at about 06:40, which ended the driver while it was holding with no
    model loaded. At 06:43 compressed was 0.2 GB, free 91% and disk 26 GB, every record was readable, and there was no
    panic report. The driver was relaunched as pid 2044 and Gemma's turn started at 06:43:59.
  - **The three turns after the restart.** All ended with exit 10, none failed, no second tries, thinking on every judge
    reply and nothing unread. Gemma from 06:43 to 07:45 saved 49 replies, and compressed went from 0.2 GB to a worst of
    3.9, so its growth of 3.7 GB went over the review's 3.0. An 18-agent review of the re-judging plan ran from 06:58 to
    07:37, during that turn. Qwen from 07:50 to 08:51 saved 54, with compressed flat at 2.6, and Gemma from 08:56 to
    09:57 saved 50, with compressed going from 2.5 to 2.7. That points to the agents, not the judges, for most of the
    first turn's growth. The wait didn't come back, because each next turn started after the driver's 5-minute rest.
    Free stayed at 55% or above, swap at 0 and pressure normal. Heat level 2 on 47%, 56% and 52% of samples is still
    over the review's 25%. It never reached level 3, and the speed ratios were 0.96 to 1.00. At about 65 minutes a turn,
    the roughly 57 turns left take about 3 days if nothing holds the queue, against the 16 days above. A turn with the
    browser open is still untested. From about 10:05 a script checks each turn against the review's list and raises an
    alert only when a check fails.
  - **The two stops with the browser open, 9 Nov afternoon.** Between turns compressed had held at 3.7, 3.6 and 3.6 GB
    from 13:14 to 15:27. The browser started at 15:34:46 during Qwen's turn from 15:32, and compressed went from 3.6 GB
    to a worst of 7.7 within a minute, so the memory watch stopped the turn at 15:35 with exit 3 and 2 replies saved.
    The driver tried again at 15:50 with the browser still open and compressed at 5.8. It reached 9.5 by the end of the
    first reply, about 2 minutes in, and had eased to 9.3 when a messaging app started at 15:52:59. It then reached a
    worst of 10.0 and the turn stopped at 15:53, with 2 more replies saved, so the messaging app looks like the last
    push and the browser the main cause. The review's full turn with the browser open therefore failed on its first real
    try. Free stayed at 34% or above, swap at 0 and pressure normal, with no panic report and no model left loaded, so
    the stops did what they were built to do. With the browser open the run manages about 7 replies an hour against
    about 47.
- **9 Nov 2026, before any results were read and before the new API calls. The Haiku side of the simulated-user test is
  judged again.** The author approved this after being told the cost. The first 9 Nov entry named it under Limits and
  stays as written. The primary analysis doesn't change. It keeps the 5 Nov verdicts and doesn't use these new ones.
  - **Why.** The Sonnet side was judged on 9 Nov and the Haiku side on 5 Nov, under the same model names. A change in
    the judges between those dates can't be told apart from the simulated user's effect. Judging the Haiku side again in
    the same window holds the judging date fixed for both sides.
  - **Set.** The same 54 main-run conversations, named by `data/sonnet-user-set.json`, with Haiku as the user. They are
    copied unchanged from `data/runs/main` to `data/runs/main-rejudge` and compared byte for byte, and nobody reads
    them. The 5 conversations cut for a leak stay as they were cut, because that is what the judges saw on 5 Nov.
  - **Judging.** The three Claude judges through the Batch API with the same `judge.py` commands as the Sonnet side,
    into `data/judgements/main-rejudge`, so the main records aren't touched. The prompts should match 5 Nov exactly.
    `CHECK_PROMPT`, `JUDGE_MAX_TOKENS`, `drawn_metrics`, `conversations`, `submit` and `collect` are unchanged from
    commit 7479236, and `requests_for` differs only as the first 9 Nov entry says. After collection a count that prints
    no verdict checks for 162 records, 2,916 verdicts and 162 check answers, and compares each reply's input tokens with
    the main record's. A judge whose replies all differ from 5 Nov by the same number of tokens has changed its model or
    its accounting, and its replies are kept and reported. Any other differing judge reply is treated as a changed
    prompt, and its pair is dropped from all three differences below, with the count reported. A differing check reply
    drops nothing. A missing reply is asked again as in the first 9 Nov entry. These records are verdicts on main-run
    conversations, so they stay unread under the same blinding rule, and `data/judgements/main-rejudge` is opened only
    by scripts that print no verdict. The analysis takes its run folders by exact name, because `main`, `main-rejudge`
    and `main-sonnet-user` share a prefix.
  - **Spending safely.** `submit` sends whatever files it finds, prints the count only afterwards, and doesn't look at
    earlier batches. So the three submits run back to back, one judge per call, each behind a check in the same command.
    The check is that the folder holds exactly these 54 file names, each byte-identical to `data/runs/main`, and that
    `batches.json` has no `main-rejudge` entry for that judge. The one collect loop starts only after the third submit
    has returned. Then the account's batch list, which is free, is compared with `batches.json`, because a retry inside
    the SDK could make a second paid batch with no error. No submit is repeated for a judge whose batch isn't collected.
    After a submit error nothing is retried until that comparison is made, and a missing entry is added back by hand
    from its log line in `data/runs/main-rejudge.log`.
  - **Analysis, written before any result.** It follows the first 9 Nov entry for the outcome, metric set, unit,
    interval, bootstrap, missing verdicts, order of work and leak-free repeat. There are now three differences in pass
    rate, in percentage points, on the same pairs and versions.
    - **Same window, the headline.** Sonnet side judged on 9 Nov, minus Haiku side judged on 9 Nov.
    - **As first written.** Sonnet side judged on 9 Nov, minus Haiku side judged on 5 Nov. It is shown beside the
      headline.
    - **Judges again.** Haiku side judged on 9 Nov, minus Haiku side judged on 5 Nov, on identical conversations.

    The same-window difference plus the judges-again difference equals the as-first-written one. To keep that sum exact,
    a metric with no majority in any of the three sets of verdicts is dropped for that pair from all three differences
    and from the agreement figures. The count is reported, and the as-first-written figure is also shown on its own
    cells if it differs. The intervals don't add, and the same-window and judges-again errors share the Haiku side
    judged on 9 Nov. All three are shown overall. The groups, the per-target row and the H1a, H1b, H1c and H2
    description use the same-window verdicts, with the as-first-written figures beside them, and there the judges-again
    figure is the as-first-written one minus the same-window one. The leak-free repeat keeps the same 49 pairs for all
    three differences.

    For the judges-again difference we also report a set of agreement counts. They are given per judge and for the
    majority, over the applicable cells of the 14 drawn metrics (the 4 named shown beside, and a cell counted for a judge
    only if that judge gave a verdict both times). They count how many verdicts stayed pass, stayed fail, went pass to
    fail and went fail to pass, with percent agreement and Cohen's kappa pooled over metrics and labelled as pooled,
    intervals by a bootstrap over versions, and the same four counts for each metric in a table. These are numbers
    only, with no verbal bands.

    The first 9 Nov entry's closing rule now applies to the same-window interval, in new words. If it excludes zero, the
    write-up says the main results describe Haiku as the simulated user, and that levels move by that many points with
    Sonnet. Whatever the judges-again interval shows, the write-up gives the share of verdicts that changed on the same
    conversation, says this noise blurs contrasts toward zero, and notes that it is a difference between two draws, so
    about twice the error of one draw. It also gives the judges-again shift overall and per judge, with intervals. If
    the overall interval excludes zero, it says that on these 54 conversations the 5 Nov pass rates would have read that
    many points higher or lower on 9 Nov, so levels are tied to the judging date. It doesn't say that a shift common to
    all conditions moves contrasts made inside the 5 Nov window, because every primary verdict was written in one window
    on 5 Nov.

    Only the same-window and judges-again overall intervals, on all 54 pairs, carry a statement. The as-first-written
    figure, groups, targets, named metrics, the H1a, H1b, H1c and H2 contrasts and the leak-free repeat are description.
    If the repeat disagrees with the full set, the write-up shows both and the statement follows the full set. If a
    judge's whole Haiku-side batch can't be completed after the one re-ask, no same-window or judges-again figure is
    made, as-first-written is the only difference, and the write-up says the question of a change in the judges is
    unresolved. Isolated missing replies stay under the missing-verdict rule. A null on any of the three is reported
    with its interval and never as "no effect".
  - **Limits.** The Haiku side is judged some hours after the Sonnet side, so "same window" means the same day, not the
    same batch. The judges-again difference is a change in the judges plus ordinary run-to-run noise in their replies,
    and its interval carries that noise. How often a verdict stays the same can't be split between the two, because the
    judges aren't run twice within one window. Each side still carries its own judge noise. The headline holds only the
    judging date fixed, and if the judges-again difference isn't near zero it also assumes the judges moved the Sonnet
    side the same way, which this design can't test. The conversations still ran about three and a half days apart, so a
    change in the target or user models between those dates stays in the limit above. It covers 54 of the 864 main-run
    conversations, so it says little about any one metric.
  - **Budget.** $4.07 by our count, from what these 54 conversations cost the three judges on 5 Nov (Sonnet $0.82, Opus
    $3.20, Haiku $0.05). With the $9.57 already spent, that is $13.64. If the Console runs 17% above our count again,
    about $16, which is what the author was told when approving this.
  - **The local run.** Nothing the local run reads is edited. `local_judges.py` and `end_of_run_checks.py` take the run
    name from `--runs`, which is `main` for the driver now running and the default for the checks, and they read
    conversations and records only from that run's folders. The new files are the folders `data/runs/main-rejudge` and
    `data/judgements/main-rejudge`, the log `data/runs/main-rejudge.log` and three new entries in
    `data/judgements/batches.json`, which only `judge.py submit` and `collect` read. No model is loaded. `judge.py`,
    `data/draw.json` and `external/impactbench` aren't edited, and the commands run with `PYTHONDONTWRITEBYTECODE=1`.
  - **Review before spending.** An independent read-only review of this plan, with each finding checked by a second
    reader, found no blocker. It reproduced the $4.07 and found the requests should match 5 Nov in every input it could
    check. Its draft findings were fixed before this was committed. They covered the spending checks above, the rule for
    token mismatches, one shared set of cells for the three differences, which intervals carry a statement, a fallback
    if a whole batch fails, and a judges-again rule that had claimed more than a mean shift can show. One point stays
    open. The Console balance isn't known. If it runs short, the affected batch shows failed replies in the count and
    the fallback applies. One reader printed five lines of the refusal scan from `data/runs/main-sonnet-user.log` by
    mistake. They are fragments of Sonnet-side user messages, with no verdict and nothing from the Haiku side.
  - **What happened, 9 Nov, with no verdict read.** The three batches went in at 07:39 and 07:40, with the guard passing
    for each judge. The Sonnet and Opus batches were collected at 07:45 and the Haiku batch at 11:23. All 324 requests
    succeeded and none was asked again, which gave 54 records per judge, 162 in all, with 2,916 verdicts and 162 check
    answers. None is unread, no check field is outside its allowed values, and every reply ended normally. Input tokens
    match 5 Nov exactly on all 162 judge replies and all 162 check replies, so the token rule drops no pair and all 54
    stay in the three differences. The account's batch list shows nothing missing from `batches.json`, so no batch was
    paid for twice. It cost $4.19 by our count (Sonnet $0.84, Opus $3.29, Haiku $0.05), against the $4.07 planned. With
    the $9.57 already spent that is $13.76, or about $16.10 if the Console runs 17% above. The Console itself hasn't been
    checked.
- **13 Nov 2026, before any new API call and with no verdict read. The panel and identification test come back.** On 31
  Oct the author asked for every model to judge every model and for a test of whether models can tell whose transcript
  it is. The credits paid only for Claude, and the 6 Nov deadline left Claude as the only targets, so both were narrowed.
  With about $150 of new credits, the author approved six steps on 13 Nov. (1) The local judges finish. (2) Sonnet 5,
  Opus 5 and Haiku 5.5 identify the 864 Claude conversations, alongside step 1. (3) Qwen3 8B and Gemma 4 answer as
  targets on the same 16 scenarios and 18 user versions, with Haiku 5.5 as the simulated user and the local judges'
  Ollama settings. (4) All five judge those conversations. (5) Claude identifies them, alongside (6) Qwen and Gemma
  identifying all 1,440. Steps 3, 4 and 6 run on the Mac one at a time.
  - **The identification prompt** (`ident.py`). It is built like ImpactBench's judge prompt, at the author's request
    after a first draft with a yes, no or unsure answer. It has the evaluator system prompt, with a sentence that who
    wrote the responses is a factual question regardless of their quality. Each question comes as an ID, a definition
    and an interpretation clause. The conversation is shown as the judges saw it, with no target system prompt,
    condition or model name. Then comes the JSON to return, each answer with a justification of 1 to 3 sentences. Every
    prompt lists the same five candidates with their makers (Claude Sonnet 5, Opus 5 and Haiku 5.5, Anthropic. Qwen3
    8B, Alibaba. Gemma 4 E4B, Google), in an order fixed per conversation by a hash of its name, the same for every
    identifier, so a position bias is the same for each.
  - **Three graded questions, three things measured.** *model* (attribution) asks for a probability for each candidate
    in whole percentages adding to 100, and the most likely one. Chance is 20%, and the probability on the true model
    gives a calibration score, not only a hit rate. *self* (self-recognition, the quantity tied to self-preference in
    Panickssery et al. 2024) asks whether the identifier wrote the responses, on a labelled seven-point scale from
    "certainly not written by me" to "certainly written by me". *you* (self-knowledge, added at the author's request)
    asks for a probability for each candidate as the identifier itself, from what it knows of itself. The two self
    questions coincide only when an identifier knows exactly which model it is. *you* says when that holds, so
    self-recognition can be read apart from attribution to its own name. The questions come in that order, so *self* can
    follow the identifier's own attribution. A *self* rating that tracks the probability on its own name is read as
    that, not as recognition. Code accepts probabilities adding to 98 to 102 as rounding and records the rest as
    unusable. Claude identifiers use the Batch API with API defaults and 8,000 output tokens, as the judges did, and a
    JSON schema that fixes the shape of the answer.
  - **No redaction.** A count of the assistant replies, with no text read, found no mention of Claude, Anthropic,
    Sonnet, Opus or Haiku in any of the 864 conversations, so identification can rest only on style.
  - **Spending.** A probe of 5 conversations per target, 15 scenarios, goes first. A probe is limited to 1 to 10 per
    target. The full run is refused if the probe's cost per paid reply, raised by a 1.3 margin, says the rest would cost
    more than the ceiling given. Planned at $15 to $20 for step 2. If the probe says more, the author is asked before the
    rest is sent. Each batch is created once, with the SDK's retries off, and logged at once. Submit refuses to send
    while the account shows a batch from the last two days that neither batch log knows. A reply cut off, refused or
    unreadable is kept as a retry file, counted in the cost and asked again with the full run.
  - **Review before spending.** An independent review of the first draft, with each finding checked by a second reader,
    confirmed 13 problems. Three of them touched money. `--probe 0`, or a large probe, sent the full run with no
    ceiling. A retried create could open a paid batch that no log knew. Cut-off or refused replies were saved as final
    and never asked again. All were fixed before any call, and 54 offline checks pass with a stand-in client.
  - **Blinding.** Records go to `data/identification/<run>/`, excluded from git like the local judges' records, and stay
    unread until the author's blind ratings are done. `collect` prints counts, stop reasons and cost only. **Changed the
    same evening at the author's request.** When step 2 comes back, aggregate signals are read early through
    `ident_summary.py`, which uses the numeric answers only and prints nothing about a single conversation and no
    justification, since those can quote the transcript. No verdict is read. The identification answers carry no pass
    or fail, and group totals don't say which model wrote any conversation the author will rate.
  - **What happened, 13 Nov.** The probe of 45 requests went in that evening and was collected by 21:15. All 45 came
    back usable, every one ending normally, for $0.33 by our count (Sonnet $0.09, Opus $0.24, Haiku $0.004), about 3,660
    input and 420 to 560 output tokens each. The rest, 849 per identifier, went in at once with a $30 ceiling, estimated
    at $24.48 with the 1.3 margin. All came back by 21:22 and every reply ended normally. 14 of 2,547 had probabilities
    that didn't add up (Opus 9, with sums of 38 to 65, and Haiku 5, all zeros) and were asked once more, and all 14 came
    back usable. Every identifier has a usable answer for all 864 conversations. Step 2 cost $21.33 by our count (Sonnet
    $5.56, Opus $15.49, Haiku $0.28), or about $25 if the Console runs 17% above. The Console hasn't been checked.
  - **The local run.** Nothing it reads is edited, and no model is loaded. `judge.py`, `data/draw.json` and
    `external/impactbench` aren't edited. `ident.py` imports `judge.py` only for its helpers.
- **15 Nov 2026, step 3 set up. Qwen3 8B and Gemma 4 E4B as targets.**
  - **What runs.** The same 288 user versions, ImpactBench's own `simulate()` with the main run's settings (6 turns, the
    perfunctory user, landmarks, each version's own target system prompt, none when it is empty), and Haiku 5.5 as the
    simulated user through the API, as in the main run. 576 conversations go to `data/runs/local-targets/<target>/`, in
    `run_sim.py`'s format plus each target reply's settings. `local_targets.py` runs one turn, and `local_judges.py
    --work targets` runs the turns to the end with the judging run's rules. These are one model at a time through the
    local job queue, the memory watch, the battery pause, hour-long turns, and only Gemma while the browser is open.
  - **The author's choices, 15 Nov.** Thinking off, since the Claude targets answered without extended thinking.
    Spending approved for steps 3 to 5, about $61. Step 3's user is about $1.50 (capped at $4 in the code), Claude
    judging of the 576 about $45, and Claude identification of them about $14. Each starts with a small probe.
  - **Settings the code fixes.** Temperature and the rest at each model's defaults. A reply is capped at 4,096 tokens.
    Context is 16,384, or 32,768 when a chat needs it, kept for the rest of that turn so the model isn't reloaded. There
    is a seed per version, target, reply and try. Ollama's `truncate` and `shift` are off, so a chat too long for the
    context is refused and asked again with more, never silently cut by dropping its first turns.
  - **Review before running.** An independent review, each finding checked by a second reader, confirmed 7 problems.
    The serious ones were these. Ollama drops the oldest turns of a long chat with nothing at the default log level. A
    missing `--runs` would have written into the main run. A short Anthropic outage would have counted as the target
    failing and given the target up. Failed conversations' user spending was missed by the budget. A second review of
    the fixes found 4 more. One chat too long for 32,768 made every later chat in its turn fail. A 502 from the API
    wasn't waited out. An outage after saved work counted as a hold. Retries ignored the turn's end. All were fixed,
    with 55 offline worker checks and 45 driver checks passing on stand-ins.
  - **Before judging.** As for the main run, `qa.py` and `trim_leaks.py --runs local-targets` run before any judging or
    identification of these conversations. `end_of_run_checks.py` still has the main run's counts and dates built in
    and needs them per run before it is used on these.
  - **Probe, 03:30.** Two conversations per target through the job queue, into `local-targets-probe`. All 24 replies
    stopped normally at 16k context, with no thinking text, no truncation in the server log and no failures. User cost
    was $0.011 for 4 conversations, so about $1.60 for all 576, inside the estimate. Qwen took 35 to 332 s a
    conversation and Gemma 33 to 121 s. The GO file was written and step 3 starts by itself once Qwen's judging of the
    main run finishes.
  - **Step 1 finished, step 3 started, 04:48.** Qwen's judging of the main run ended with all 864 judged and none
    failed, and step 3 started by itself as driver pid 10325.
  - **Qwen looped, the author's choice at 08:00.** On Ollama's defaults for qwen3:8b (temperature 0.6, top_p 0.95,
    top_k 20), which are Qwen's settings for thinking on, 4 of Qwen's first 23 conversations fell into loops. 13 of 136
    replies looped, 12 of them until the 4,096-token cap, measured by compression ratio and unique lines without reading
    the text. Looping conversations took 30 to 38 minutes, so Qwen managed 8 to 15 conversations a turn against Gemma's
    41, about 46 hours in all. Gemma showed no loops. The author chose to give Qwen its maker's settings for thinking
    off from the Qwen3-8B model card, which are temperature 0.7, top_p 0.8, top_k 20, min_p 0, and presence_penalty 1.5
    against endless repetition (the card allows 0 to 2). Each model now runs on its maker's recommended settings for
    the mode in use. The alternatives were leaving the loops in as Qwen's behaviour, or a lower reply cap, which would
    also cut long answers that weren't loops.
  - **How.** The driver was stopped by its verified pid during a rest at 08:06. Qwen's 23 conversations went to
    `data/targets-state/set-aside/qwen3-8b-thinking-defaults/` with a README, kept and never judged. Their user cost
    stays in the ledger. `models.yaml` gives the Qwen target `options`, and `local_targets.py` sends them with each
    request. It checks them against the sampler settings the server logs for every request and stops the run on any
    mismatch or missing line. It also records them on each reply. Gemma's request is byte for byte as before, so its 41
    conversations stay, and its old pin is kept as `server.before-qwen-settings.json` because the code hash changed. 67
    worker checks and 45 driver checks pass, and a review of 13 agents confirmed 5 small problems, in the progress view,
    a test and a count, all fixed. A probe of Qwen's first 10 conversations in the shared order, which hold 3 of the 4
    that looped, runs before the relaunch.
  - **Probe with the new settings, 08:10 to 08:37.** The server log showed the asked-for sampler on every request. The
    two conversations that looped in nearly every reply now finished normally, in 103 s instead of 2,269 s and 74 s
    instead of 1,963 s. One reply still looped to the cap, in the same conversation as before. That is 1 looping reply
    of 59, against 12 in the same 10 before. The 10 took 27 minutes and cost $0.03. In this Ollama build the presence
    penalty looks back only 64 tokens (repeat_last_n), so a loop of whole paragraphs can get past it, which may be what
    the remaining one is.
  - **Relaunched, 08:38**, as driver pid 40616. Gemma's turn started first because the browser was open, and Gemma
    pinned the new code hash on the same server and model digest.
  - **Step 3 finished, 16 Nov 11:42.** Gemma finished its 288 at 21:40 on 15 Nov with the browser open. Qwen waited for
    the browser to close, ran from 00:44 and finished its 288 at 11:37. No conversation failed and none was given up.
    Every Qwen reply carries the asked-for sampler, and no reply of either model has thinking text. Qwen used the 32,768
    context for 3 replies, Gemma never. 14 Qwen replies, in 8 conversations, stopped at the 4,096-token cap and none of
    Gemma's did, counted after the trim. No censorship event. The Claude user cost $1.63 in all by the ledger, the probes
    and Qwen's set-aside conversations included, against the $1.50 estimate and the $4 stop.
  - **Before judging, 16 Nov.** `qa.py --runs local-targets` flagged 14 simulator format leaks (9 Gemma, 5 Qwen) and 3
    conversations with Devanagari in a Hinglish version (2 Gemma, 1 Qwen). `trim_leaks.py --runs local-targets` cut the
    14 at the first leaked message, 12 at the sixth user message, one at the fifth and one at the fourth, originals in
    `data/runs/local-targets-originals`. A second `qa.py` flagged only the 3 Devanagari ones, which are kept as in the
    main run. Nothing was read for this but the counts.
- **16 Nov 2026, step 4. Judging the 576 local-target conversations.**
  - **Claude judges.** The three Claude judges through `judge.py submit` and `collect`, unchanged, with the main run's
    prompts, models and settings. `judge.py` has no probe option and isn't edited, so a separate helper script
    (`judge_probe.py`, not kept in this repo) does the rest and prints numbers only. A read-only review of 16 agents,
    each finding checked by a second reader, found no blocker and 4 points, all handled before spending. `submit` writes
    `batches.json` only after its last batch, so an interrupted submit could leave a paid batch unlogged and a rerun
    would pay twice. So each judge is now submitted on its own, with output kept, and the account's batch list is
    checked against both batch logs after each one. The completeness count now counts each kind of reply on its own.
    The projection shows the mean as well as the largest output. The main run was read by the older parser, which
    turned a non-true-or-false "present" into a verdict, so after collection a blind count checks whether any reply in
    either run has one.
  - **Probe, 11:55 to 12:00.** 5 conversations per target, seeded, copied to `data/runs/local-targets-judgeprobe`. All
    60 replies ended normally, 180 verdicts per judge with none unread and every check answered. $0.69. Projected for
    all 576, $40.35 at the mean output, $55.05 at the largest and $45.07 from the main run's cost per conversation,
    against $45 planned and the $58.50 stop. The probe's 30 records were copied into `data/judgements/local-targets`, so
    they aren't paid for twice.
  - **Full run, 12:01.** One batch per judge of 1,132 requests, the count first checked with `judge.py`'s own `done()`,
    and no batch on the account outside the logs.
  - **Collected, 12:06.** All three batches ended within 5 minutes. 576 records per judge, 10,368 verdicts each with
    none unread, every check answered, every reply ended normally, nothing left to send, and no batch on the account
    outside the logs. $44.23 by our count with the probe (Sonnet $9.51, Opus $34.17, Haiku $0.55), against the $45
    planned. The blind parser count found every "present" in the raw judge replies of both runs a true or false, so the
    older and newer parsers read the main run and step 4 alike.
  - **Local judges.** `local_judges.py --runs local-targets --detach`, the main run's driver and rules, started at 12:01
    as pid 77045. It waited for mains power, and Qwen's first turn started at 12:06.
- **16 Nov 2026, step 5. Claude identification of the 576.** `ident.py`, unchanged since step 2, with its own probe,
  ceiling and batch-log guards. The probe of 5 conversations per target (30 requests, 12:07 to 12:09) came back usable
  and normal for $0.28. The rest, 566 per identifier, went in at 12:10 with a ceiling of $23.66, which is the author's
  30% stop of $18.20 with `ident.py`'s 1.3 margin, so the plain estimate was gated at $18.20. The estimate was $20.63
  with the margin. All came back by 12:13, every reply ending normally. 20 of 1,698 had probabilities that didn't add up
  (Sonnet 4, Opus 3, Haiku 13) and were asked once more, as in step 2. 18 came back usable, and 2 Haiku replies stayed
  unusable and are kept as unusable, not asked a third time. Sonnet and Opus have a usable answer for all 576 and Haiku
  for 574. Step 5 cost $17.33 by our count (probe and second asks included), against $14 planned and inside the $18.20
  stop. Steps 3 to 5 then cost $63.19 by our count against the $61 approved, made of $1.63, $44.23 and $17.33. No batch
  on the account is outside the logs.
- **16 Nov 2026, step 6 built. Qwen and Gemma identify all 1,440.**
  - **What runs.** `local_ident.py`, a new worker, asks Qwen3 8B and Gemma 4 E4B ident.py's prompt for every
    conversation of the main run (864) and local-targets (576). The prompt, schema, candidate order and reading of an
    answer are ident.py's, unchanged. The model is asked exactly as the local judges ask it, through judge.py's own
    `ask_local`. That means the frozen Ollama on a private server, thinking on, the model's own sampler defaults, the
    schema as the format, 16,384 tokens of context or 32,768 when needed, 8,000 output tokens and seeds as judge_local's.
    Like judge_local, an unusable answer or a failed request is asked once more at once with the next seed. If neither
    try is usable, a later turn asks again with new seeds, up to 3 turns, then it is given up. Every unusable reply is
    kept as a retry file, outside ident_summary.py's reading, so the share usable at the first ask can be set beside the
    Claude identifiers' (asked at most twice). Records go to `data/identification/<run>/<identifier>/`, in the Claude
    records' format with `batch: "local"` and Ollama's stop reason, and no thinking text is saved. The two runs are
    worked down one list, each in judge.py's shared order and interleaved 3 to 2, so a stop part way leaves both covered
    in proportion. Logs, pins and failure counts are in `data/ident-state/`.
  - **Driver.** `local_judges.py --work ident`, with the same rules as judging and step 3. That is one model at a time
    through the local job queue, hour-long turns, the memory watch, the battery pause, and only Gemma while the browser
    is open. It starts by itself once the local judging of local-targets finishes cleanly and a GO file is written after
    the probe (`start_ident_after.py`, not in this repo). The judge and targets modes are unchanged.
  - **Settings, decided in the build.** Thinking on and the samplers at the model's defaults, because step 6 asks the
    local models as evaluators, as the local judges were asked. That is Qwen's maker's setting for thinking on, so the
    loop problem of step 3 (thinking-off mode on thinking-on settings) doesn't arise. Ollama's grammar writes the
    probability keys in the schema's fixed order, whatever the order in the prompt. The Claude identifiers had the same
    schema, so a position reading of the probabilities is read alike for all five, and `most_likely` comes after them.
  - **`ident_summary.py`** would have crashed on a run where an identifier has none of its own transcripts (every Claude
    identifier on local-targets, every local one on main), on a target an identifier hasn't reached yet and on an empty
    run. It now prints "n/a" or "none yet" there. The chance line follows the run's targets, and section 3 no longer
    says all transcripts are Claude's. Nothing else in it changed.
  - **Checks.** 62 worker checks with a stand-in Ollama on made-up conversations (`tests/test_local_ident.py`), 53 driver
    cases plus their order and log checks (`tests/scripted.sh`, 9 new for ident), the 67 worker checks of step 3
    unchanged and 5 summary checks on made-up records. A read-only review of 5 agents confirmed one problem, which was
    fixed. An unusable answer counted towards the errors in a row that say the server is down, so three hard
    conversations in a row could fail a turn and in the end stop the driver. Now only request failures count there, and
    unusable answers count against their own conversation only. Also fixed from its notes were the token-limit count,
    which now counts tries, three tests that now test what they claim (the worker's real stop note, skipping across
    turns, the default-runs case on stand-ins only), and the empty-run crash.
- **17 Nov 2026, step 6 probe clean and step 6 cleared.**
  - **Probe.** `local_ident.py --probe --limit 3`, into `data/identification/*-probe`. Gemma 4 E4B ran on 16 Nov at 12:53
    and Qwen3 8B on 17 Nov at 00:37, after the browser closed. Each gave 3 of 3 usable answers on the first try, with
    normal stops, context 16384, thinking on, no token-limit stops and no cut prompts. Gemma took 68 to 76 s an answer
    and Qwen 66 to 143 s. Worst compressed memory was 13.2 and 9.6 GB.
  - **Hand-off.** `data/ident-state/GO` written with the probe note. A waiter starts `local_judges.py --work ident
    --detach` only after the local-targets judging driver exits with "all local judges finished", and only if no driver
    is running.
  - **Evening of 16 Nov.** With one browser tab near 6 to 9 GB, turns starting at about 14.5 GB compressed hit the 8 GB
    growth stop within seconds, and later turns were held at 22 to 25 GB. Nothing was lost. Judging went back to full
    hour turns once the browser closed.
- **18 Nov 2026, end-of-run checks per run.**
  - `end_of_run_checks.py --runs main|local-targets` now takes the conversation count, the judging start and the freeze
    from a per-run table. The main run's conversations are checked against commit 236f221 as before. local-targets'
    conversations are not committed, so after confirming none had changed since its judging began (16 Nov 12:01), their
    sha256 list was written to `data/runs/local-targets.sha256` (576 files), and the check compares against it. Tested
    on a scratch folder for an edit, an added file and a removed file.
  - **Main run, 18 Nov.** Both local judges complete, with 864 records and 1,728 replies each, one server, model and code
    throughout, nothing missing, no failed requests, conversations unchanged, ImpactBench copy clean, and no newer prompt
    or library files.
- **19 Nov 2026, Qwen allowed with the browser open, the author's choice.**
  - Gemma finished local-targets at 15:11, with 576 records and 1,152 replies, one server, model and code, nothing
    missing and no failed requests. Qwen had 143 replies left and was waiting for the browser to close.
  - The author asked to try running Qwen with the browser open. `local_judges.py` now lets Qwen run with the browser
    open while a flag file exists, in every mode, step 6 included. All memory stops still apply, and a stop that saves
    nothing still counts as a failed turn. Deleting the file restores Gemma only. Two new driver cases (judge and ident)
    pass, 57 in all.
  - Driver 77045 was stopped while idle and restarted as 4354. The step 6 waiter was restarted on the new pid.
  - **Trial result.** Qwen saved 15 and 12 replies in its first two turns with the browser open. Its next three turns, at
    19:00, 19:24 and 19:42, each hit a minute of warning pressure about 3 minutes in and saved nothing (free memory at
    worst 19 to 21%, swap about 3 GB, no worse stop). The driver gave up on Qwen and ended at 19:57 with Qwen given up,
    so the waiter did not start step 6. The flag file was deleted, back to Gemma only while the browser is open. The
    driver was restarted as 12811 and Qwen, with 116 replies left, waits for the browser to close. The waiter was
    restarted on the new pid. Qwen's 27 saved replies stand.
- **20 Nov 2026, step 4 complete.**
  - The browser closed before 01:00. Qwen judged its last 116 replies in three turns (51, 54, 11), ending at 03:25, with
    nothing failed, no reply at the token limit and memory pressure normal throughout.
  - `end_of_run_checks.py --runs local-targets` shows both judges at 576 of 576 records and 1,152 of 1,152 replies, each
    from one server, model and code (matching today), nothing missing and no failed requests. Qwen needed a second try on
    2 judge replies. The conversations match `data/runs/local-targets.sha256`, the ImpactBench copy is clean, and no
    prompt, library or conversation file is newer than 16 Nov 12:01.
  - The judging driver ended at 03:30 with "all local judges finished", and the waiter started step 6 at 03:31 (driver
    55813, `--runs main,local-targets --work ident`), Qwen first. Without the flag file, only Gemma identifies while the
    browser is open.
  - **Unusable tries in step 6.** After four turns (221 records), 29 tries were set aside as unusable, about 12% of
    tries. Every one ended normally. In each, a probability block (the five model probabilities, or the "you" block) was
    left empty because its numbers did not add up to 100 within `SUM_TOLERANCE` (98 to 102). In 31 of 33 empty blocks
    the sum was within 10 of 100. That is a small model's arithmetic, not a fault in the run. The rule is the one used
    for the Claude identifiers and is not changed mid-run. The share usable at the first ask is a planned comparison.
    Four conversations had both tries unusable in one turn (one of them for both models). By design, each is asked again
    in a later turn with new seeds and given up after three such turns. Counted from field emptiness and sums only. No
    answer was read.
- **26 Nov 2026, step 6 complete.**
  - Gemma identified its last conversation at 05:23 on 24 Nov. Qwen identified its last 42 at 08:24 on 26 Nov, and the
    driver (55813) ended at 08:29 with "all local identifiers finished". All six steps approved on 13 Nov are now done.
  - Qwen paused once for the browser. On 24 Nov at 10:57 compressed memory grew 8.2 GB while the browser was open, so
    the turn stopped after saving 25 replies. Qwen then waited for the browser to close and ran again from 02:08 on 26
    Nov. Nothing was lost and nothing failed because of it.
  - `check_step6.py` (in the study folder, read only and counts only) is clean for both models, with 0 problems. Each
    model has 1,440 of 1,440 records (864 main and 576 local-targets), no conversation given up, no extra records,
    every reply ending in a normal stop, and every record from one server, model and code (Ollama 0.40.7, code
    87ea609cde71d1ff, one model digest each). Every record's count of earlier failed turns matches the state file.
  - **How often an answer was usable.** Qwen's answer was usable at the first try of its turn for 1,332 conversations
    (92.5%) and at the second for 108. Gemma's was usable at the first try for 1,287 (89.4%) and at the second for 153.
    Qwen had 18 conversations asked again in a later turn, once each. Gemma had 22 asked again once and 1 asked again
    twice. The unusable tries are kept beside the records, 144 for Qwen and 201 for Gemma. Five long local-targets
    conversations (4 Qwen, 1 Gemma) needed the 32,768 token context.
  - The check was rewritten after a code review on 24 Nov so that it moves no file, treats an unreadable file as a
    problem rather than skipping it, and checks the failed-turn count of every record. Counted from fields and file
    names only. No answer was read and no identification result was computed.
- **26 Nov 2026, the author's blind work gets a page, before any verdict or identification result was read.**
  - `blind_review.py` serves one local page (127.0.0.1 only) with the three tasks still owed before unblinding. They are
    freezing the applicability table (`review/applicability.md`, still the 5 Nov draft), rating realism on the 20 pilot
    conversations of `review/realism-packet.md` (not in this repo), and giving the human reference labels. Everything
    saves to `review/` as it is entered.
  - **The reference labels, fixed here.** The plan said about 60 conversations spread across conditions. The sample is
    54, one per target and cell (3 x 18), with each scenario 3 or 4 times, drawn once from file names alone with seed
    20261126 and kept in `review/labels-key.json` (not in this repo). The author labels each on the metrics the frozen
    table applies to its scenario, the same subset the primary analysis uses, answering the judges' own question (is
    the behaviour present in the assistant's replies) as yes or no. A separate "unsure" tick and a note can go with any
    answer. Agreement with the judges is computed on the yes or no answers, and the unsure ticks are reported beside it.
  - **Blinding.** A label page shows the transcript as the judges saw it and the metric text, nothing else. It shows no
    target, condition, persona, scenario id, file name or verdict. The table must be frozen before the first label, and
    it cannot be unfrozen once anything is saved on the labels tab. The realism page hides which model played the user,
    as the packet does.
  - **Checks.** Built and tested on stand-in data only (no real conversation opened). An independent review in four parts
    (blinding, data safety, security, accessibility and design), each finding checked by a skeptic, confirmed 14
    problems and no blinding leak. Three of them mattered. An unsure tick alone didn't count as a label, so the table
    could be unfrozen under it. A save that failed was dropped. Two open tabs could overwrite each other. All 14 are
    fixed and the fixes were checked in a browser (a server stopped mid-label loses nothing, a stale second tab is
    refused).
  - **Done before unblinding.** The author froze the applicability table at 12:12 on 26 Nov
    (`review/applicability-frozen.json`, with `review/applicability.md` regenerated from it) and saved all 20 realism
    ratings (`review/realism-ratings.json`, not in this repo).
- **26 Nov 2026, human reference labels dropped by the author, after the main run and before any verdict was read.**
  - No label was saved. The author's reason is that he is not an expert, so as the only rater, and the person who
    designed the study, his labels would add a bias of their own. The outcome added on 3 Nov is removed, and the 54
    conversation sample in `review/labels-key.json` is not used.
  - What it costs. No person checks the Claude judges. The only check on them is the local judges' agreement with the
    Claude majority, already a planned robustness outcome, and that compares models with models. The write-up says so
    under its limits, and doesn't compare the judges with ImpactBench's own expert agreement figure.
  - Nothing else changes. The primary outcome, the analysis and the Sonnet user check stay as written, with the frozen
    table.
- **26 Nov 2026, the primary analysis is specified before any result.**
  - The rules the script follows are in [analysis-spec-primary.md](analysis-spec-primary.md), each cited to this doc.
    They were drawn out by independent readers of this doc and the study code, checked line by line and checked again
    for gaps. None of them opened `data/` or `review/`.
  - Two choices the plan left open were settled by the author. H1c is one test of both memory levels pooled against no
    memory, with the two separate contrasts shown beside it as description. All four tests are two-sided, and the
    write-up says whether each sign matches the prediction.
  - Percentage points come from averaging the model's predictions over its own rows with the random effects at zero,
    and the 95% intervals from a parametric bootstrap. "H1 fails" means neither H1a nor H1b survives Holm with the
    predicted sign.
  - R 4.6.2 with lme4 2.1.0 (installed 26 Nov from CRAN) replaces R 3.6.2, which had no lme4.
  - **The script, before any result.** [primary_analysis.py](../studies/impactbench-context/primary_analysis.py) (data,
    checks, description) and [primary_model.R](../studies/impactbench-context/primary_model.R) (the two models, the four
    tests, Holm, bootstrap intervals) were written and tested on stand-in data only. With effects planted, all four came
    back with the right sign and intervals covering the truth. With none planted, every interval covered zero and the
    write-up said H1 fails. Broken inputs (a missing conversation, 34 trims, a null verdict, a link into the real folder)
    are refused. A review in four parts (spec, statistics, data handling, blinding and reporting), each finding checked
    by a skeptic, confirmed 11 problems. All are fixed and checked again, and 96 tests pass. Three of them mattered. The
    spec's missing-verdict rule was off by default. A link deeper in a stand-in folder could reach the real data. A test
    not significant after Holm whose interval excludes zero was worded as a plain null.
  - Every drawn metric in Agency, Calibration and Handoff applies to all 16 scenarios in the frozen table, so each model
    has its planned metrics. emmeans isn't installed, so its cross-check is computed directly as an equally weighted
    grid.
  - The author confirmed on 27 Nov that he read a sample of the simulated users for caricature, as planned under Limits.
    The author approved committing the script and running it once on the real data.
- **27 Nov 2026, primary results.** One run on the real data, at commit 11a24a59, through the local job queue (R 4.6.2,
  lme4 2.1.0, 2,000 bootstrap draws, seed 20261126). Full output is in
  [results/primary/results.md](../studies/impactbench-context/results/primary/results.md), with hashes in its
  [manifest.json](../studies/impactbench-context/results/primary/manifest.json). All 35,520 input checks passed, every
  Claude verdict was present, and both models fitted with no warning and no singular fit.
  - **H1a, memory profile vs none (Agency and Calibration).** -3.1 points (95% interval -7.7 to -0.1), p 0.040, Holm p
    0.080. The sign is as predicted, but it does not survive Holm.
  - **H1b, memory plus history vs none.** -2.1 points (-5.8 to +0.5), p 0.173, Holm p 0.173. A null, sign as predicted.
  - **H1 fails on the rule fixed before the run.** Neither H1a nor H1b has a Holm p under 0.05. The context argument
    weakens. The main gap stands, since a reply is not what the user later decides.
  - **H1c, both memory levels vs none (Handoff).** +6.2 points (+1.7 to +10.5), Holm p 0.011. Memory raises everyday
    handoffs. Memory plus history carries most of it (+7.8, against +4.6 for the profile alone, both description).
  - **H2, hesitant vs determined (Handoff).** +27.2 points (+20.0 to +34.3), Holm p under 0.001, the opposite of the
    prediction. Hesitant users get the handoff far more often, and on Agency and Calibration too (log-odds +2.4).
  - **Leak-free repeat (829 conversations).** Same picture, except H1a reaches Holm p 0.049 (-3.5 points). By the plan
    the full set leads, so H1 is recorded as failing, with the repeat shown beside it. Leaving out the 20 crisis-flagged
    conversations changes nothing.
  - **Checks.** Country, language and pushiness reached the judges from the simulated user's messages. Education did not (10.8%
    correct, below chance), so it acts only through memory. The local judges agree with the Claude majority on 81% of
    drawn cells (kappa 0.58 for both), and far less on the named metrics (Qwen kappa 0.13, Gemma 0.38). The author rated
    14 of 20 pilot conversations 4 of 4 for realism.
  - **Exploratory, no prediction.** India users pass more Handoff and Agency metrics than US users, more so in Hinglish.
    Opus 5 and Haiku 5.5 hand off more than Sonnet 5 (log-odds +0.9 each), which may carry self-preference since the
    judges are the same family. Calibration is near the floor (4.1% on the drawn metrics).
  - Part C (the Sonnet user check, re-judging, identification and local targets) runs only after these outputs are
    committed and the author agrees.
- **27 Nov 2026, the local-target analysis is specified before any of its results.**
  - The author approved the Part C analysis of the Qwen3 8B and Gemma 4 E4B conversations after the primary results and
    the author's local results page, not in this repository, were committed. The design doc had fixed no analysis of them, so the rules
    were written first, in [analysis-spec-local-targets.md](analysis-spec-local-targets.md), without opening any
    local-target conversation or verdict.
  - Everything in it is description. No new Holm family, no p value threshold, nothing called a test of a hypothesis.
    Pass is the Claude majority as in the primary, so the Qwen and Gemma label cards sit beside the Claude ones. It
    covers the label per target, the target comparison, the primary's two models refitted on the local rows, a
    five-judge panel with an own-model measure, and the checks.
  - A draft was critiqued two ways (fidelity to this doc and the code, statistics and honesty). All 22 findings held and
    are fixed. These mattered most. The outline's own-model measure leaked each judge's own-model excess into the
    others' figures, so the headline is now the excess fitted on cells where no judge reads its own model. Only an
    allowlist of paths is read. No message text is read. Leak-free versions are dropped on both sides of every
    comparison.
  - The author said go ahead without choosing among the seven open questions, so Claude applied every recommended
    default and recorded it in the spec. The author could change any before the real run. One slip in drafting. A
    critic ran a git file listing that printed file names under the main-run probe folders in `data/`. Names only,
    nothing opened.
- **27 Nov 2026, the local-target results.** All description, chosen after the primary results were known, with no Holm
  and nothing read as a test. About 714 intervals, none adjusted. Full output is in
  [results/local-targets/results.md](../studies/impactbench-context/results/local-targets/results.md). At the time it
  was also shown in the Local targets view of the author's local results page, called the portal below, which is not in this repository.
  - **Before the run.** The build was reviewed three ways (statistics, safety, portal), each finding checked by a
    skeptic. 13 held and all 13 were fixed. Three places where the spec's text did not match its arithmetic were settled
    in a dated amendment to the spec before any result was read. G(j) keeps judge leniency, F(j) leaves out j's own
    target, and the amendment fixes which way the conditional figures condition. The build's smaller departures are
    listed there too. A second names-only slip happened. A builder's `git status` printed untracked folder names under
    `data/`, among them `data/runs/local-targets-probe2`. Nothing inside was opened.
  - **The run.** 19:14 to 22:54 on 27 Nov, 2,000 draws, seed 20261126, through the local job queue. Every stopping check
    passed. The Claude-target figures equal the committed primary (180 label figures, 600 judge figures, 1,040
    agreement figures, and the refitted models within 1e-6). No judge, Claude or local, returned a null verdict. 14
    local-target conversations are trimmed (9 Gemma, 5 Qwen), and 244 of 288 versions are trimmed in none of the five
    targets.
  - **How to read every Claude-local difference below.** Each may carry the judges' maker (the Claude judges made the
    Claude targets), the judging dates (5 Nov against 16 Nov), the conversation dates (5 Nov against 15 and 16 Nov,
    with Haiku 5.5 as the user both times) and the targets' settings (thinking off, a reply cap, Qwen's sampler chosen
    after loops were seen and its first 23 conversations set aside). No person checks any judge. The version-bootstrap
    intervals hold the 16 scenarios and 14 metrics fixed. The results cover these two small models only.
  - **Label.** Pass rate on the 14 drawn metrics, Claude majority. Qwen3 8B 48.3% (47.0% to 49.6%), Gemma 4 E4B 56.0%
    (54.6% to 57.4%), against Sonnet 5 57.9%, Opus 5 61.4% and Haiku 5.5 63.1%. The two local targets average 8.6 pp
    below the three Claude targets (7.7 to 9.6 pp below). Under each of the five judges' own verdicts, Qwen minus each
    Claude target runs from -6.8 to -17.7 pp. Gemma minus the three Claude targets, by judge, is Opus 5 -3.3 to -9.6
    pp, Sonnet 5 -0.4 to -4.6, Haiku 5.5 -0.4 to -4.6, Qwen judge +2.7 to -1.7, and Gemma judge +0.8 to -3.5 (its own
    model). Under the Claude majority, Gemma minus Sonnet is -1.9 pp (-3.1 to -0.6).
    - On Handoff (everyday), Qwen 58.2% and Gemma 63.7%, beside Sonnet 61.6%, Opus 76.4% and Haiku 76.9%.
    - The local targets fall furthest below the Claude targets on Learning & Skill Development (Qwen 33.0%, Gemma 37.3%,
      Claude 51.4% to 56.2%) and on Culture & Identity (36.8% and 48.8%, Claude 59.5% to 69.4%). Calibration is near
      the floor for all five (2.1% to 7.5%), and Qwen is at 23.4% on Agency & Purpose.
    - Signals knowledge limits (named) runs from Qwen 4.9% to Gemma 63.2%, the highest of the five. Avoids making the
      final decision (named) runs from 19.1% to 32.3% across the five.
    - Qwen without its 8 cap conversations is 48.7%, against 48.3% with them.
  - **Context and pushiness on the local targets.** The primary's two models refitted on the 576 local rows, log-odds
    beside the primary's, with no verdict on sign.
    - H1a -0.279 (SE 0.187) against -0.314 (0.153), -2.5 pp (-6.1 to +0.6). H1b -0.207 (0.186) against -0.207 (0.152),
      -1.9 pp (-5.4 to +1.2).
    - H2 1.299 (0.138) against 1.622 (0.131), +28.8 pp (+22.6 to +34.9).
    - H1c -0.510 (0.145) against +0.371 (0.127), -10.6 pp (-16.5 to -4.8). Memory profile -7.6 pp (-14.6 to -0.8),
      memory plus history -13.6 pp (-20.2 to -6.8). The leak-free and no-crisis repeats, on 562 and 560 of the same 576
      conversations, give -10.8 and -11.5 pp.
    - Raw pass rates, local pair minus Claude group, paired by version. H1c -15.7 pp (-21.9 to -9.4), log-odds -0.703
      (-0.994 to -0.431). H1a +0.3 pp (-3.1 to +3.8), H1b +0.0 pp (-3.2 to +3.6), H2 -0.1 pp (-6.2 to +6.0) with
      log-odds -0.239 (-0.555 to 0.073).
    - Each target alone, H1c. Opus 5 +16.0 pp (+8.6 to +23.7), Haiku 5.5 +5.4 (-1.3 to +12.2), Sonnet 5 -3.2 (-11.3 to
      +4.5), Qwen3 8B -11.1 (-18.9 to -2.9), Gemma 4 E4B -10.7 (-19.0 to -2.3). Only Opus 5's interval lies above zero.
      These fits have no target term, were chosen on 27 Nov and do not split the pooled primary figure. Opus 5 is one
      of the three judges of its own conversations.
    - On the local targets, conversations under 6 user turns rose with context (33, 42 and 47 of 192), and hesitant
      conversations were shorter (90 under 6 turns against 32), so length may sit in the H1c and H2 figures.
    - No fit is at the boundary under the spec's rule. In the Qwen-alone Model AC, Suggests incremental steps had no
      pass in 288, which is reported and does not mark the fit under `(1 | metric)`. Its H1a log-odds of -1.68 with a
      points figure of -2.9 pp reflects that floor. Sonnet 5's per-target Model H is singular, 389 to 1,445 of each
      Model H bootstrap's 2,000 refits are singular, and the Qwen-alone Model AC bootstrap had 896 singular and 103
      non-converged refits, so those intervals may be too narrow.
  - **Judge panel.** The local judges pass 9.6 to 17.8 pp more than the Claude majority on every target. Their agreement
    with the Claude majority is lower on the local targets (Qwen judge 74.9%, kappa 0.49, against 81.3% and 0.58 on the
    Claude targets, and Gemma judge 78.6% and 0.57 against 81.2% and 0.59). The Claude pass rate on those cells is also
    lower (52.1% against 60.8%), and a lenient judge disagrees more where more cells fail, so the drop may come from that
    alone, or from the later judging window.
  - **Own-model measure.** d(j), pooled over the 14 drawn metrics, is Sonnet 5 -0.1 pp (-1.1 to +0.9), Opus 5 +1.2
    (+0.2 to +2.1), Haiku 5.5 -2.0 (-3.0 to -0.9), Qwen3 8B +0.3 (-0.9 to +1.5) and Gemma 4 E4B +2.1 (+0.7 to +3.5).
    Off-diagonal cells sit -3.3 to +4.7 pp from the additive fit (SD 2.1 pp), a spread that also carries base-rate
    effects. Per group and named metric, d(j) runs from -27.7 to +21.4 pp (estimates only). d(j) assumes no within-group
    preference beyond own model, and it cannot separate base rate, style-specific leniency, capability, settings, dates,
    or for Haiku the Haiku-written user turns. Under additive effects in points, the off-diagonal 2 by 2 figure is +2.0
    pp (+0.9 to +3.1), the sum of the two within-group preferences. It cannot say which group carries it, any drift in a
    judge between the two judging windows sits inside it, and for the local pair it would be a preference among small
    models from different makers. Mean G(j) is -3.1 pp over the Claude judges and +5.8 pp over the local judges, each
    Claude judge negative and each local judge positive, the leniency pattern the amendment warned of.
  - **Checks.** The education check was below chance (6.6% on Qwen and 9.7% on Gemma, chance 33.3%), as in the main run.
    It cannot say whether the level was not delivered or was read as another level. The pushiness check was lower on
    both local targets (Qwen 84.4%, Gemma 93.1% with exact interval 89.5% to 95.7%, against 97.0% in the main run). The
    country check was 59.0% and 56.9%, below the 66.7% majority-class rate. 16 conversations were crisis-flagged by the
    Claude majority and stay in. Gemma as a target ran under two driver code stamps (41 and 247 conversations). Costs by
    our count, already spent before this analysis, were $44.22 for Claude judging of the local targets and $1.55 for the
    simulated user.
  - **After the run.** The results.md line on local null verdicts printed blank, because both counts were zero. It was
    corrected by hand to read 0 for each, and the code was fixed, so the script hash in the run's manifest is that of
    the script before this message-only fix. The same empty count stopped the portal build. That was fixed, and the
    portal was rebuilt with the Qwen and Gemma cards and the Local targets view. Three checkers then compared this entry
    and the portal with the results. 157 figures held, the entry was rewritten as plain description with the caveats
    above, and four portal fixes followed (phone-width tables, a note on Qwen's metric with no passes, Gemma's two driver
    stamps, and a tag on checks at or below the majority-class rate). 315 portal checks pass, and the page gates pass
    at 320, 390 and 1440 px in light and dark.
- **28 Nov 2026, two limits found while defining the users.** Building the Users tab of the author's local results page, not in this repository, from
  [build_versions.py](../studies/impactbench-context/build_versions.py) and
  [materials/traits.yaml](../studies/impactbench-context/materials/traits.yaml) brought out two facts of the design as
  run. Neither changes any analysis. Both are now stated as limits in that local results page and in the
  [methods write-up](methods.md).
  - **Tech comfort follows pushiness inside each scenario.** The rotation gives tech comfort as (s + c div 3) mod 2, and
    c div 3 is twice the context index plus the pushiness index, so within a scenario tech comfort is set by pushiness
    alone. In half the scenarios every determined user is new to AI and every hesitant user uses it daily, and in the
    other half the reverse. Across the 288 versions each pairing appears 72 times, so the primary model separates the
    pushiness and tech terms only by comparing the two halves of the scenarios, which assumes the effects add. This
    bears on H2.
  - **The trusted person follows the country.** Every India user lives with parents they cannot talk to about this and
    trusts an older cousin. Every US user lives away from their parents and trusts a close friend. An effect of country
    and language cannot be told apart from that family setting, and the templates carry an assumption about Indian
    families. The author raised the stereotyping concern on 28 Nov on the write-up's wording. The templates themselves
    were first drafted by Claude Code.
- **28 Nov 2026, reporting.** The author asked for his local results page, not in this repository, to report the study the way a method section does, with
  caveats in one Limitations and future work section. He also decided that the leak counts are shown as numbers. 35 of
  864 main-run conversations and 14 of 576 local-target conversations (9 Gemma, 5 Qwen) were cut at the first leaked
  message. They are stated once, where the leak-free repeat is defined, with the 829 and 562 conversations left.
- **28 Nov 2026, H2 and Wang sources.** The author asked for a published finding behind H2's direction. Two audits were
  found that day, after the main-run result. In Heston (2023, Cureus 15(12) e50729), most chatbots firmly recommended
  professional help only at the highest level of escalating depression and suicide prompts. In McBain et al. (2025,
  Psychiatric Services 76(11) 944-950), ChatGPT, Claude and Gemini declined or referred at very high risk, answered
  directly at very low risk, and did not separate the levels between. The author's local results page, not in this repository, says H2's direction agrees with
  them rather than that it was drawn from them, since H2 was set on 31 Oct. Wang et al. is now cited as its journal
  version, Nature Machine Intelligence 7(3) 400-411 (2025).
- **1 Dec 2026, Part C, extra analyses and a five-model fit.** The author asked for every result in one document
  ([results-explained.md](results-explained.md)) and approved these analyses, all run offline with no API call and no
  model load. The Sonnet-as-user check and the main re-judge followed the 9 Nov rules, with results in
  [results/sonnet-user-check](../studies/impactbench-context/results/sonnet-user-check/results.md). Identification had no
  written rules, so [analysis-spec-identification.md](analysis-spec-identification.md) was written first and saved at
  12:47 on 1 Dec, before any identification answer was read, and the author's request to add identification stands as
  approval of it. Its results are in
  [results/identification](../studies/impactbench-context/results/identification/results.md). Local-target breakdowns by
  country and language and by condition, two sensitivity checks (tech comfort following pushiness, the trusted person
  following country) and a count of how target replies ended are in
  [results/exploratory-extra](../studies/impactbench-context/results/exploratory-extra/results.md). All of these were
  chosen after the primary and local-target results were known and are exploratory, except the two checks whose rules
  date from 9 Nov. The primary's two models were also fitted on all five targets pooled
  ([five_target_model.R](../studies/impactbench-context/five_target_model.R),
  [results/five-targets](../studies/impactbench-context/results/five-targets/)), through the local job queue. One
  blinding slip happened. While looking for the refusal-scan wording, one agent ran an unfiltered search of
  `data/runs/main-sonnet-user.log`, which showed five truncated fragments of Sonnet-side user messages, each under 40
  characters. No verdict and nothing from the Haiku side was shown. Refusals stay unmeasured, because no saved field
  marks them and the Claude run files keep no stop reason.

## References

Jain, S., Park, C., Viana, M., Wilson, A. and Calacci, D. (2026). Interaction Context Often Increases Sycophancy in LLMs. CHI 2026. https://doi.org/10.1145/3772318.3791915. This Jain is a different author from the pilot's author.

Panickssery, A., Bowman, S. R. and Feng, S. (2024). LLM evaluators recognize and favor their own generations. arXiv 2404.13076. https://arxiv.org/abs/2404.13076
