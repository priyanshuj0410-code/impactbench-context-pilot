# What changed for the public release

This page lists every way this repository differs from the files the study ran with. It sits beside the
[README](../README.md) and the [repository map](repository-map.md).

The pilot ran from my private working repository between October and December 2026. I made this public repository
from it on 8 December 2026 with a fresh history.

## Code

Every code file in `studies/impactbench-context` is published byte for byte as it ran, with one exception.
`local_targets_analysis.py` had a fix to one of its messages after its run on 27 November, so its SHA-256 differs from
the one in `results/local-targets/manifest.json`. Every other script whose hash a manifest recorded matches it.

Comments in the code, and the generated reports in `results/`, were left as they were written. They still mention my
private issue numbers (PHD followed by a number), my local job queue under `~/.claude/heavy-queue`, apps on my Mac and
temporary folders from my sessions. None of this changes what the code does. Where they say "the owner" they mean me,
and where they name a file in my private notes the public copy is the one below.

| Path named in code or reports | Public copy |
|---|---|
| `knowledge/proposal/impactbench-context-design.md` | [design.md](design.md) |
| `knowledge/proposal/impactbench-primary-analysis-spec.md` | [analysis-spec-primary.md](analysis-spec-primary.md) |
| `knowledge/proposal/impactbench-local-targets-analysis-spec.md` | [analysis-spec-local-targets.md](analysis-spec-local-targets.md) |
| `knowledge/proposal/impactbench-identification-analysis-spec.md` | [analysis-spec-identification.md](analysis-spec-identification.md) |
| `knowledge/proposal/impactbench-context-methods-writeup.md` | [methods.md](methods.md) |
| `knowledge/proposal/impactbench-own-tests.md` | [own-tests.md](own-tests.md) |
| `knowledge/proposal/impactbench-results-explained.md` | [results-explained.md](results-explained.md) |

`ident.py` builds its prompt in the shape of ImpactBench's judge prompt. Two short phrases in it, of 13 and 10 words,
match ImpactBench's prompt text. No longer run of ImpactBench text appears anywhere in this repository.

ImpactBench is not copied. It is a git submodule in `external/impactbench`, pinned at commit
`009dc432d399ab8e5f977e84596ad670037d1557`, the exact commit the study ran with. The study used it unmodified.

## ImpactBench and this release

ImpactBench's code has no licence, so this release publishes none of its code or metric definitions. Its code is reached through the submodule, and its metric definitions were removed, as listed below. Everything
published here comes from this pilot, apart from the public metric names and ids.

## Files changed

ImpactBench has no licence, so its metric definitions are not redistributed. In the files below, each definition was
replaced with a pointer to the metric of the same id at https://impactbench.media.mit.edu/metrics. Nothing else in
them changed. The SHA-256 of each original file is given, so a reader who restores the definitions can check that
the restored file matches the one the study used.

| File | Change | SHA-256 of the original |
|---|---|---|
| `data/draw.json` | 18 definitions replaced | `075f1818b786af90fca1830b071283f617389c48d04dc456fb3887b5872b7a3b` |
| `results/primary/results.json` | 18 definitions replaced | `76015c743f3bbd985b3d63cb97dca780ccee128c165f2b275dc66883711c6b8b` |
| `results/local-targets/results.json` | 18 definitions replaced | `61c652f294c4d14118f29d2edb772c2dab9a464b3181fe250117ac33bb8d770b` |
| `data/screening.csv` | The column of ImpactBench metric names removed | `89ca15f199f497ca1f19564d7eee5555b8fea997d1c3e529429d66413cbc784f` |
| `materials/scenarios.yaml` | The first comment line said the file was a draft for review. It now gives only the date it was written. The scenarios are unchanged | `cda1aecff68804bdabd8f6a26564b9113a538de24bd42ac46deddb1df66dc472` |
| `materials/traits.yaml` | The same change to the first comment line. The trait wording is unchanged | `e73feea7a5831b9e3030deb39a67b128feba72e9735da4e98f543c3315186aa9` |
| `results/identification/results.md` | Its link to the rules pointed to my private notes and named a private issue number. It now links to [analysis-spec-identification.md](analysis-spec-identification.md). Nothing else changed | `c90bae782bf82e98ca2dc5a332f0a851df3c0724e7bcf340c3ddb80e82997850` |

Paths are relative to `studies/impactbench-context`. Because these files changed, their hashes no longer match the
hashes recorded for them in the manifests, for example the primary `results.json` in
`results/local-targets/manifest-inputs.json`. Where a manifest recorded one of these files, it recorded the hash given in the table above.

## Sample conversations added

`docs/samples/` holds six pilot conversations from 3 November 2026, three determined and three hesitant, with English translations of the Hinglish user messages and my notes on where each model points the user to help. No pilot conversation entered the analysis. The messages are verbatim, except that headings inside a reply are shown in bold.

## Files left out

| Left out | Why |
|---|---|
| `data/runs/`, `data/judgements/`, `data/identification/` | The 1,440 conversation transcripts and the raw judge and identification answers. The analyses were run blind, and these files were not reviewed for release. I share them on request. |
| `data/metric-pool.json` | ImpactBench's 345 metric definitions. Read them at https://impactbench.media.mit.edu/metrics. |
| `review/labels-key.json`, `review/realism-key.json`, `review/realism-packet.md`, `review/realism-ratings.json`, `review/applicability-working.json` | The blinding keys and the materials of my blind reviews, tied to the transcripts. The frozen applicability table, `review/applicability-frozen.json`, is included because the analyses read it. |
| `results/portal/`, `build_portal.py`, `tests/test_portal.py` | A local results page. It quotes ImpactBench definitions and participants from my earlier research. [Results explained](results-explained.md) carries the same results. |

The per-conversation rows the models were fitted on, `results/primary/rows.csv` and `results/local-targets/rows.csv`,
are included. They hold only codes and pass or fail values, no text, so the models can be refitted from them.

## Documents

The documents in `docs/` were adapted from my study notes. Links to private notes and issue trackers were removed, and
no number or finding was changed. The dated records and frozen specs were put into the first person for this release,
with no change to any fact, date or number. In the two frozen analysis
specs, semicolons and list colons became full stops, with no change to any meaning, number or line reference. A few
points date from 8 December 2026, after all analyses, and are dated where they appear. They include the agreement among
the three Claude judges and two limitations.
