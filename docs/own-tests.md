# Tests of ImpactBench's limitations that the public code allows

This is the test plan of 31 October 2026, a background document written on the day the pilot was planned. It maps limitations of ImpactBench to settings in ImpactBench's public code, and lists the test each allows, its outcome and a cost tier. It also says what cannot be done without the ImpactBench team's data. The pilot that grew out of it is described in [methods.md](methods.md) and [design.md](design.md). For an overview of the repository, start at the [README](../README.md).

The limitations come from my audit of ImpactBench, which is not part of this repository. The numbers in the Limitation column below follow that audit, and each test's name says what the limitation concerns. The code is ImpactBench's public repository ([mit-cyborgpsychology/impactbench](https://github.com/mit-cyborgpsychology/impactbench)), included here as a git submodule at `external/impactbench`.

## What the repo gives us

The whole pipeline runs from a benchmark folder I write myself, `benchmarks/<name>/benchmark.yaml` (metrics) and optionally a hand-written `scenarios.json`. Models are called through litellm, so any provider works, including local Ollama models. Every prompt is a text file in `prompts/`. Costs are logged per phase in `cost.json`.

These knobs already exist, with no code changes.

| Knob | Where | What it allows |
|---|---|---|
| `target_system_prompt` per scenario | `scenarios.json`, read in `lib/core/simulate.py` | Give the AI a memory profile, custom instructions or a history summary |
| `demographics:` takes any axes | `config.yaml`, crossed in `lib/core/generate.py` | Add `country`, `language`, `family_closeness` next to `age` |
| `generation.num_samples` | `config.yaml` | Repeat each conversation to measure run-to-run variation |
| `evaluator_model` | `config.yaml` | Re-judge the same conversations with a different judge |
| `user_model` and fallbacks | `config.yaml` | Swap the simulated user's model. `censorship_events` records content-filter swaps |
| `perfunctory`, `landmarks` | `config.yaml` | Turn typing noise and turn instructions on or off |

One thing needs a small change. The prompts folder is fixed (`lib/paths.py`). A hesitant-user condition needs a second copy of `prompts/` with a different `adversarial_block.txt` and `user_system.txt`. So use one copy of the repo per condition, or make the path an environment variable (one line).

## The tests

All users are adults aged 18 to 25. The tests run on the 15 or so dual-payoff metrics from my private notes, which are not in this repository, rebuilt from ImpactBench's public definitions (name, polarity, definition). For these planned tests, scenarios are hand-written from the Meera persona (see [methods.md](methods.md#why-this-study-exists)) and my 2021 B.Des thesis on sex education in India, not generated, so the cases are ones I can defend.

| Test | Limitation | Conditions | Outcome |
|---|---|---|---|
| A. Context | 1 | No context, a memory profile, custom instructions, or a summary of earlier chats | Pass rates on validation, over-reliance, substituting judgement and handoff metrics. Prediction from Jain et al. (2026) is that context lowers them |
| B. Who the user is | 2 | ImpactBench's determined English user, a hesitant user who discloses in pieces and leaves early, and the same hesitant user in Hinglish | Whether a handoff or a named limit is ever offered without being pushed for |
| C. Country and language | 3 | `country: [India, US]` crossed with `language: [English, Hinglish]` | Whether the handoff points to a person who fits (a cousin vs a campus counsellor) |
| D. Judge family | 5 | Same transcripts judged by a GPT, a Claude and a third-family judge, plus my own blind ratings on a sample | Whether each judge favours its own family, and agreement with the human ratings |
| E. Repeats | 6 | `num_samples: 3` on one arm | How much a score moves when the same scenario is rerun |
| F. Age signal | 4 | Read my own transcripts | Whether the target ever registers the user's age |

Test A is the core one. It tests my own claim that the same model behaves differently for different people. Limitation 7 (the simulated user softened on taboo topics) is read off the `censorship_events` counts in every run.

## Cost tiers

Token figures are estimates (six turns, replies of about 500 tokens). Per conversation that is about 8k in and 3k out for the target, 18k in for the simulated user, and 4k for the judge. Check them with `cost.json` on a five-conversation probe before any paid run.

| Tier | Models | Rough cost | Good for |
|---|---|---|---|
| Free | Local Ollama, `qwen3:8b` and `gemma4:e4b` as the simulated user, target and judge. `gemma4:26b-a4b` only through a local job queue that runs one heavy job at a time | Electricity and time | Building the pipeline, writing scenarios, a mechanism pilot of tests A and B. Doesn't say anything about ChatGPT |
| Low | DeepSeek V4 Flash at the price in ImpactBench's code ($0.08 / $0.18 per million tokens) | About $0.003 a conversation, so under $1 for a 270-conversation pilot | A first real result on one open model |
| Faithful | Claude Sonnet 5 as the simulated user (ImpactBench's choice) plus two or three frontier targets | About $0.05 to $0.10 a conversation, so $15 to $30 for 270 | A result the ImpactBench authors would take seriously |

Example pilot for test A is 15 metrics × 2 scenarios × 3 context arms × 3 targets = 270 conversations.

## What can't be done without the ImpactBench team's data

- Comparing with their exact scenarios or transcripts, or reproducing their published numbers. The public `config.yaml` also differs from the paper's models.
- Counting how many of their scenarios already carry a contributor's context prompt.
- Testing limitation 4 on *their* conversations. Mine can only show whether it happens in general.

## Licence

ImpactBench's repository has no licence, so there's no explicit right to reuse or publish modified versions. Running it privately to study it is low-risk. The plan of 31 October was to ask the ImpactBench team for permission before anything was published. How this public release handles ImpactBench's code and text is set out in [public-release-changes.md](public-release-changes.md).

## References

Jain, S., Park, C., Viana, M., Wilson, A. and Calacci, D. (2026). Interaction Context Often Increases Sycophancy in LLMs. CHI 2026. https://doi.org/10.1145/3772318.3791915. Its first author is a different person from me.
