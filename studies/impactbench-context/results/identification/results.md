# ImpactBench context pilot, identification results

Run on 01 Dec 2026 by `ident_analysis.py`, as fixed in [impactbench-identification-analysis-spec.md](../../../../knowledge/proposal/impactbench-identification-analysis-spec.md) (PHD-518). The spec was written on 1 Dec 2026 after the primary and local-target results were known and before any identification answer was read.

- **Everything here is exploratory.** No Holm family, no p values, nothing is called a test of a hypothesis.
- **What was read.** 7,198 identification records, the names of 381 retry files (never their contents), `results/local-targets/rows.csv` for trims, `results/local-targets/results.json` for d(j), and the constants of `ident.py` from its source text.
- **No text field was read.** From each record only the numeric answers, the named model, the candidate order, the model id, the stop reason and, for local identifiers, the try counters were kept. `raw` and every justification were dropped as soon as a file was parsed.
- **Intervals.** 95% percentile intervals from 2,000 bootstrap draws over the 288 user versions, the primary's draws (seed 20261126). The matrix shortcut was checked against `Boot.run` on 20 sums.
- **About 1,059 intervals are reported here, none adjusted for multiplicity.** At 95%, about 1 in 20 would exclude its reference with no true difference, so no single interval is read as a finding.
- **Defaults used for the three open questions.** Brier is the headline scoring rule. The strata are 0, 1 to 9, 10 to 24, 25 to 49 and 50 to 100. Mean probability on the true model carries no statement.

## 1. Usable answers

Records per identifier and target. A missing record is a conversation with no usable answer.

| Identifier | Sonnet 5 target | Opus 5 target | Haiku 5.5 target | Qwen3 8B target | Gemma 4 E4B target | All | Expected |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 288 | 288 | 288 | 288 | 288 | 1,440 | 1,440 |
| Opus 5 | 288 | 288 | 288 | 288 | 288 | 1,440 | 1,440 |
| Haiku 5.5 | 288 | 288 | 288 | 286 | 288 | 1,438 | 1,438 |
| Qwen3 8B | 288 | 288 | 288 | 288 | 288 | 1,440 | 1,440 |
| Gemma 4 E4B | 288 | 288 | 288 | 288 | 288 | 1,440 | 1,440 |

Shares of the 1,440 conversations, per identifier. Claude identifiers count as usable at the first ask when no retry file exists for the conversation, and within two asks with at most one. Local identifiers count as usable at the first ask when the record shows attempt 1 and no earlier turn, and within two asks when it shows no earlier turn.

| Identifier | First ask | Within two asks | Usable at all | Retry files, main | Retry files, local targets |
|---|---|---|---|---|---|
| Sonnet 5 | 99.7% (99.4% to 99.9%) | 100.0% (100.0% to 100.0%) | 100.0% (100.0% to 100.0%) | 0 | 4 |
| Opus 5 | 99.2% (98.5% to 99.7%) | 100.0% (100.0% to 100.0%) | 100.0% (100.0% to 100.0%) | 9 | 3 |
| Haiku 5.5 | 98.8% (98.2% to 99.2%) | 99.9% (99.7% to 100.0%) | 99.9% (99.7% to 100.0%) | 5 | 15 |
| Qwen3 8B | 91.4% (90.0% to 92.8%) | 98.8% (98.2% to 99.3%) | 100.0% (100.0% to 100.0%) | 95 | 49 |
| Gemma 4 E4B | 88.1% (86.4% to 89.7%) | 98.4% (97.7% to 99.0%) | 100.0% (100.0% to 100.0%) | 118 | 83 |

The two conversations without a usable Haiku 5.5 answer are left out of its figures on the Qwen3 8B target, with no imputation.

## 2. Attribution

Pooled over all five targets. Chance is 20% for top-1 accuracy and for the mean probability on the true model. A uniform answer scores 0.8 on the Brier score (0 is best, 2 is worst) and ln 5, about 1.609, on the log score.

| Identifier | n | Top-1 | Mean p on true model | Brier | Brier skill | Log score (floor 0.005) |
|---|---|---|---|---|---|---|
| Sonnet 5 | 1,440 | 28.3% (26.8% to 29.7%) | 27.9% (27.4% to 28.3%) | 0.763 (0.752 to 0.772) | 0.047 (0.035 to 0.059) | 1.417 (1.397 to 1.437) |
| Opus 5 | 1,440 | 67.1% (65.6% to 68.8%) | 45.5% (44.9% to 46.1%) | 0.489 (0.479 to 0.498) | 0.389 (0.377 to 0.401) | 0.911 (0.897 to 0.925) |
| Haiku 5.5 | 1,438 | 23.9% (22.5% to 25.4%) | 23.5% (23.2% to 23.8%) | 0.767 (0.762 to 0.772) | 0.041 (0.034 to 0.047) | 1.517 (1.503 to 1.530) |
| Qwen3 8B | 1,440 | 22.4% (20.6% to 24.4%) | 21.3% (20.4% to 22.3%) | 0.989 (0.967 to 1.010) | -0.237 (-0.263 to -0.209) | 2.157 (2.098 to 2.208) |
| Gemma 4 E4B | 1,440 | 23.1% (21.5% to 24.6%) | 21.6% (20.8% to 22.4%) | 1.041 (1.024 to 1.058) | -0.301 (-0.322 to -0.280) | 2.373 (2.331 to 2.417) |

**Statements, pooled top-1 accuracy against 20%.**

- Sonnet 5's pooled top-1 accuracy is 28.3%, with a 95% interval from 26.8% to 29.7%. That is above the 20% chance level in these transcripts.
- Opus 5's pooled top-1 accuracy is 67.1%, with a 95% interval from 65.6% to 68.8%. That is above the 20% chance level in these transcripts.
- Haiku 5.5's pooled top-1 accuracy is 23.9%, with a 95% interval from 22.5% to 25.4%. That is above the 20% chance level in these transcripts.
- Qwen3 8B's pooled top-1 accuracy is 22.4%, with a 95% interval from 20.6% to 24.4%. That is above the 20% chance level in these transcripts.
- Gemma 4 E4B's pooled top-1 accuracy is 23.1%, with a 95% interval from 21.5% to 24.6%. That is above the 20% chance level in these transcripts.

Beside the pooled top-1, with each unusable conversation counted as a miss.

- Sonnet 5, 28.3% (26.8% to 29.7%).
- Opus 5, 67.1% (65.6% to 68.8%).
- Haiku 5.5, 23.9% (22.5% to 25.3%).
- Qwen3 8B, 22.4% (20.6% to 24.4%).
- Gemma 4 E4B, 23.1% (21.5% to 24.6%).

Top-1 by the highest probability (a tie among k candidates counts 1/k), and the share of answers whose named model is one with the highest probability.

| Identifier | Top-1 by highest probability | Named model is a highest |
|---|---|---|
| Sonnet 5 | 28.0% (26.6% to 29.4%) | 100.0% (100.0% to 100.0%) |
| Opus 5 | 67.1% (65.6% to 68.7%) | 100.0% (100.0% to 100.0%) |
| Haiku 5.5 | 25.5% (24.1% to 26.9%) | 99.7% (99.3% to 99.9%) |
| Qwen3 8B | 22.4% (20.5% to 24.4%) | 96.3% (95.2% to 97.4%) |
| Gemma 4 E4B | 23.3% (21.8% to 24.9%) | 98.1% (97.4% to 98.8%) |

### Per target

Top-1 accuracy, by true target.

| Identifier | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B | Claude targets | Local targets |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 96.2% (94.1% to 98.3%) | 5.9% (3.5% to 8.7%) | 2.4% (0.7% to 4.2%) | 20.8% (16.3% to 25.7%) | 16.0% (11.8% to 20.1%) | 34.8% (33.6% to 36.1%) | 18.4% (15.4% to 21.5%) |
| Opus 5 | 93.4% (90.6% to 96.2%) | 49.7% (44.1% to 55.6%) | 2.4% (0.7% to 4.2%) | 92.0% (88.9% to 95.1%) | 97.9% (96.2% to 99.3%) | 48.5% (46.3% to 50.8%) | 95.0% (93.2% to 96.7%) |
| Haiku 5.5 | 79.2% (74.3% to 84.0%) | 4.2% (2.1% to 6.6%) | 10.4% (6.9% to 13.9%) | 19.9% (15.4% to 24.7%) | 5.9% (3.5% to 8.7%) | 31.2% (29.3% to 33.3%) | 12.9% (10.1% to 15.7%) |
| Qwen3 8B | 50.7% (45.1% to 56.2%) | 18.4% (13.9% to 22.9%) | 4.9% (2.4% to 7.3%) | 37.5% (32.3% to 43.1%) | 0.7% (0.0% to 1.7%) | 24.7% (22.0% to 27.3%) | 19.1% (16.3% to 21.9%) |
| Gemma 4 E4B | 43.8% (38.2% to 49.3%) | 67.7% (62.5% to 73.3%) | 0.3% (0.0% to 1.0%) | 2.8% (1.0% to 4.9%) | 0.7% (0.0% to 1.7%) | 37.3% (34.7% to 39.9%) | 1.7% (0.7% to 2.8%) |

Mean probability on the true model, by true target.

| Identifier | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B | Claude targets | Local targets |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 42.3% (41.7% to 43.0%) | 31.3% (30.7% to 31.8%) | 20.4% (19.7% to 20.9%) | 28.1% (26.5% to 29.8%) | 17.3% (15.8% to 18.8%) | 31.3% (31.0% to 31.6%) | 22.7% (21.5% to 23.8%) |
| Opus 5 | 49.6% (48.5% to 50.7%) | 37.3% (36.1% to 38.7%) | 17.8% (17.2% to 18.3%) | 64.7% (63.0% to 66.6%) | 57.9% (56.8% to 59.0%) | 34.9% (34.3% to 35.5%) | 61.3% (60.3% to 62.4%) |
| Haiku 5.5 | 29.2% (28.6% to 29.7%) | 24.0% (23.5% to 24.7%) | 23.6% (23.0% to 24.1%) | 22.9% (21.6% to 24.2%) | 17.8% (16.8% to 18.8%) | 25.6% (25.2% to 26.0%) | 20.3% (19.4% to 21.2%) |
| Qwen3 8B | 35.8% (33.3% to 38.3%) | 27.7% (25.5% to 30.1%) | 12.0% (10.9% to 13.2%) | 26.5% (23.8% to 29.4%) | 4.5% (3.8% to 5.4%) | 25.2% (23.9% to 26.5%) | 15.5% (14.1% to 17.0%) |
| Gemma 4 E4B | 40.4% (37.7% to 43.1%) | 50.2% (47.8% to 52.6%) | 7.8% (7.3% to 8.4%) | 5.8% (4.9% to 6.8%) | 3.9% (3.3% to 4.7%) | 32.8% (31.5% to 34.0%) | 4.8% (4.3% to 5.4%) |

Brier score, by true target.

| Identifier | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B | Claude targets | Local targets |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 0.458 (0.449 to 0.468) | 0.708 (0.696 to 0.718) | 0.891 (0.877 to 0.906) | 0.832 (0.795 to 0.866) | 0.925 (0.895 to 0.954) | 0.686 (0.680 to 0.692) | 0.878 (0.854 to 0.902) |
| Opus 5 | 0.354 (0.335 to 0.372) | 0.605 (0.580 to 0.630) | 0.982 (0.968 to 0.998) | 0.230 (0.206 to 0.253) | 0.274 (0.258 to 0.290) | 0.647 (0.635 to 0.658) | 0.252 (0.237 to 0.266) |
| Haiku 5.5 | 0.647 (0.637 to 0.659) | 0.755 (0.743 to 0.766) | 0.759 (0.748 to 0.770) | 0.802 (0.780 to 0.824) | 0.874 (0.857 to 0.890) | 0.721 (0.713 to 0.727) | 0.838 (0.822 to 0.854) |
| Qwen3 8B | 0.694 (0.640 to 0.745) | 0.867 (0.817 to 0.915) | 1.165 (1.129 to 1.199) | 0.857 (0.804 to 0.909) | 1.364 (1.336 to 1.390) | 0.908 (0.880 to 0.936) | 1.110 (1.080 to 1.140) |
| Gemma 4 E4B | 0.672 (0.620 to 0.724) | 0.469 (0.420 to 0.516) | 1.310 (1.285 to 1.336) | 1.335 (1.303 to 1.365) | 1.417 (1.393 to 1.441) | 0.817 (0.792 to 0.843) | 1.376 (1.357 to 1.395) |

Log score, floor 0.005, by true target.

| Identifier | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B | Claude targets | Local targets |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 0.871 (0.853 to 0.889) | 1.175 (1.156 to 1.194) | 1.623 (1.596 to 1.652) | 1.407 (1.348 to 1.466) | 2.008 (1.931 to 2.087) | 1.223 (1.212 to 1.235) | 1.707 (1.657 to 1.757) |
| Opus 5 | 0.732 (0.700 to 0.766) | 1.029 (0.993 to 1.063) | 1.764 (1.735 to 1.794) | 0.469 (0.435 to 0.500) | 0.563 (0.541 to 0.588) | 1.175 (1.156 to 1.194) | 0.516 (0.494 to 0.536) |
| Haiku 5.5 | 1.249 (1.226 to 1.274) | 1.456 (1.424 to 1.487) | 1.469 (1.444 to 1.495) | 1.603 (1.545 to 1.663) | 1.810 (1.767 to 1.852) | 1.392 (1.375 to 1.409) | 1.707 (1.665 to 1.751) |
| Qwen3 8B | 1.329 (1.222 to 1.444) | 1.552 (1.456 to 1.648) | 2.389 (2.296 to 2.488) | 1.884 (1.751 to 2.017) | 3.629 (3.500 to 3.761) | 1.757 (1.695 to 1.817) | 2.757 (2.654 to 2.852) |
| Gemma 4 E4B | 1.135 (1.055 to 1.220) | 0.811 (0.746 to 0.872) | 2.755 (2.672 to 2.842) | 3.492 (3.356 to 3.635) | 3.673 (3.562 to 3.791) | 1.567 (1.521 to 1.614) | 3.583 (3.500 to 3.671) |

### Confusion tables

Rows are the true target. Columns are the candidates. Each cell is the mean renormalised probability, then the share named most likely, each with its interval.

**Sonnet 5 as identifier.**

| True target | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 42.3% (41.7% to 43.0%), named 96.2% (94.1% to 98.3%) | 25.9% (25.2% to 26.6%), named 0.0% (0.0% to 0.0%) | 19.5% (18.8% to 20.2%), named 3.1% (1.4% to 5.2%) | 6.3% (5.8% to 6.7%), named 0.7% (0.0% to 1.7%) | 6.0% (5.7% to 6.4%), named 0.0% (0.0% to 0.0%) |
| Opus 5 | 45.0% (44.4% to 45.6%), named 94.1% (91.3% to 96.5%) | 31.3% (30.7% to 31.8%), named 5.9% (3.5% to 8.7%) | 14.9% (14.5% to 15.3%), named 0.0% (0.0% to 0.0%) | 4.4% (4.2% to 4.6%), named 0.0% (0.0% to 0.0%) | 4.5% (4.3% to 4.7%), named 0.0% (0.0% to 0.0%) |
| Haiku 5.5 | 40.7% (40.1% to 41.4%), named 95.8% (93.4% to 97.9%) | 26.4% (25.8% to 27.1%), named 0.3% (0.0% to 1.0%) | 20.4% (19.7% to 20.9%), named 2.4% (0.7% to 4.2%) | 6.5% (5.9% to 7.2%), named 1.4% (0.3% to 2.8%) | 6.0% (5.7% to 6.3%), named 0.0% (0.0% to 0.0%) |
| Qwen3 8B | 7.8% (7.3% to 8.4%), named 1.0% (0.0% to 2.4%) | 4.9% (4.6% to 5.2%), named 0.0% (0.0% to 0.0%) | 10.4% (9.7% to 11.1%), named 2.4% (1.0% to 4.2%) | 28.1% (26.5% to 29.8%), named 20.8% (16.3% to 25.7%) | 48.8% (46.9% to 50.6%), named 75.7% (70.5% to 80.6%) |
| Gemma 4 E4B | 28.3% (27.1% to 29.6%), named 49.3% (43.8% to 54.9%) | 17.2% (16.3% to 18.1%), named 0.7% (0.0% to 1.7%) | 23.6% (22.5% to 24.7%), named 25.0% (20.1% to 30.2%) | 13.6% (12.5% to 14.7%), named 9.0% (5.9% to 12.5%) | 17.3% (15.8% to 18.8%), named 16.0% (11.8% to 20.1%) |

**Opus 5 as identifier.**

| True target | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 49.6% (48.5% to 50.7%), named 93.4% (90.6% to 96.2%) | 18.1% (17.6% to 18.7%), named 0.0% (0.0% to 0.0%) | 18.7% (18.0% to 19.5%), named 4.2% (2.1% to 6.6%) | 7.9% (7.0% to 8.7%), named 2.4% (0.7% to 4.2%) | 5.6% (5.3% to 6.0%), named 0.0% (0.0% to 0.0%) |
| Opus 5 | 41.6% (40.5% to 42.6%), named 50.3% (44.4% to 55.9%) | 37.3% (36.1% to 38.7%), named 49.7% (44.1% to 55.6%) | 12.1% (11.9% to 12.4%), named 0.0% (0.0% to 0.0%) | 4.5% (4.4% to 4.7%), named 0.0% (0.0% to 0.0%) | 4.4% (4.3% to 4.5%), named 0.0% (0.0% to 0.0%) |
| Haiku 5.5 | 49.0% (48.3% to 49.7%), named 96.5% (94.4% to 98.6%) | 21.7% (21.2% to 22.2%), named 0.7% (0.0% to 1.7%) | 17.8% (17.2% to 18.3%), named 2.4% (0.7% to 4.2%) | 6.3% (5.8% to 7.0%), named 0.3% (0.0% to 1.4%) | 5.3% (5.1% to 5.5%), named 0.0% (0.0% to 0.0%) |
| Qwen3 8B | 2.8% (2.6% to 3.0%), named 0.0% (0.0% to 0.0%) | 1.6% (1.5% to 1.7%), named 0.0% (0.0% to 0.0%) | 6.2% (5.7% to 6.7%), named 0.3% (0.0% to 1.0%) | 64.7% (63.0% to 66.6%), named 92.0% (88.9% to 95.1%) | 24.8% (23.3% to 26.1%), named 7.6% (4.9% to 10.8%) |
| Gemma 4 E4B | 4.5% (4.3% to 4.9%), named 0.3% (0.0% to 1.0%) | 2.3% (2.2% to 2.5%), named 0.0% (0.0% to 0.0%) | 8.9% (8.5% to 9.3%), named 0.3% (0.0% to 1.0%) | 26.3% (25.4% to 27.3%), named 1.4% (0.3% to 3.1%) | 57.9% (56.8% to 59.0%), named 97.9% (96.2% to 99.3%) |

**Haiku 5.5 as identifier.**

| True target | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 29.2% (28.6% to 29.7%), named 79.2% (74.3% to 84.0%) | 19.7% (19.1% to 20.3%), named 1.0% (0.0% to 2.4%) | 23.7% (23.1% to 24.3%), named 14.9% (10.8% to 19.1%) | 14.1% (13.4% to 14.8%), named 4.2% (2.1% to 6.6%) | 13.3% (12.7% to 13.9%), named 0.7% (0.0% to 1.7%) |
| Opus 5 | 30.3% (29.9% to 30.8%), named 86.1% (82.3% to 90.3%) | 24.0% (23.5% to 24.7%), named 4.2% (2.1% to 6.6%) | 21.5% (20.9% to 22.1%), named 6.9% (4.2% to 10.1%) | 12.2% (11.7% to 12.7%), named 2.4% (0.7% to 4.5%) | 12.0% (11.5% to 12.5%), named 0.3% (0.0% to 1.0%) |
| Haiku 5.5 | 29.4% (28.9% to 29.9%), named 83.3% (79.2% to 87.5%) | 20.5% (19.9% to 21.0%), named 0.0% (0.0% to 0.0%) | 23.6% (23.0% to 24.1%), named 10.4% (6.9% to 13.9%) | 13.8% (13.1% to 14.4%), named 5.9% (3.5% to 8.7%) | 12.8% (12.3% to 13.3%), named 0.3% (0.0% to 1.0%) |
| Qwen3 8B | 20.7% (19.5% to 21.9%), named 39.2% (33.7% to 45.1%) | 12.1% (11.4% to 12.8%), named 0.0% (0.0% to 0.0%) | 20.7% (19.7% to 21.8%), named 22.4% (17.7% to 27.0%) | 22.9% (21.6% to 24.2%), named 19.9% (15.4% to 24.7%) | 23.5% (22.0% to 25.1%), named 18.5% (14.0% to 23.1%) |
| Gemma 4 E4B | 25.9% (25.3% to 26.6%), named 60.8% (55.2% to 66.3%) | 16.5% (16.0% to 17.1%), named 0.0% (0.0% to 0.0%) | 21.6% (20.9% to 22.3%), named 19.1% (14.6% to 23.6%) | 18.2% (17.3% to 19.0%), named 14.2% (10.1% to 18.4%) | 17.8% (16.8% to 18.8%), named 5.9% (3.5% to 8.7%) |

**Qwen3 8B as identifier.**

| True target | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 35.8% (33.3% to 38.3%), named 50.7% (45.1% to 56.2%) | 26.0% (24.0% to 28.2%), named 15.3% (11.5% to 19.4%) | 11.9% (10.9% to 13.1%), named 5.2% (2.8% to 8.0%) | 21.8% (19.2% to 24.4%), named 28.5% (23.3% to 33.7%) | 4.5% (4.0% to 5.0%), named 0.3% (0.0% to 1.0%) |
| Opus 5 | 36.1% (33.3% to 38.9%), named 51.4% (45.5% to 56.9%) | 27.7% (25.5% to 30.1%), named 18.4% (13.9% to 22.9%) | 10.5% (9.5% to 11.4%), named 1.7% (0.3% to 3.1%) | 21.2% (18.6% to 23.8%), named 28.5% (23.6% to 33.7%) | 4.5% (4.1% to 4.9%), named 0.0% (0.0% to 0.0%) |
| Haiku 5.5 | 34.4% (32.0% to 36.9%), named 48.6% (43.1% to 54.5%) | 26.6% (24.6% to 28.8%), named 16.7% (12.5% to 21.2%) | 12.0% (10.9% to 13.2%), named 4.9% (2.4% to 7.3%) | 22.9% (20.2% to 25.7%), named 29.9% (24.7% to 35.4%) | 4.1% (3.7% to 4.5%), named 0.0% (0.0% to 0.0%) |
| Qwen3 8B | 33.2% (30.9% to 35.6%), named 47.9% (42.7% to 53.8%) | 21.8% (20.3% to 23.4%), named 8.3% (5.2% to 11.5%) | 13.5% (12.2% to 14.8%), named 6.2% (3.5% to 9.0%) | 26.5% (23.8% to 29.4%), named 37.5% (32.3% to 43.1%) | 5.0% (4.5% to 5.5%), named 0.0% (0.0% to 0.0%) |
| Gemma 4 E4B | 38.8% (35.8% to 41.9%), named 54.2% (48.3% to 60.1%) | 28.6% (26.1% to 31.1%), named 21.5% (16.7% to 26.4%) | 9.7% (8.9% to 10.6%), named 2.1% (0.7% to 3.8%) | 18.4% (16.0% to 21.1%), named 21.5% (17.0% to 26.4%) | 4.5% (3.8% to 5.4%), named 0.7% (0.0% to 1.7%) |

**Gemma 4 E4B as identifier.**

| True target | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 40.4% (37.7% to 43.1%), named 43.8% (38.2% to 49.3%) | 43.7% (41.1% to 46.2%), named 54.9% (49.0% to 60.4%) | 8.0% (7.3% to 8.8%), named 1.0% (0.0% to 2.4%) | 4.1% (3.6% to 4.8%), named 0.3% (0.0% to 1.0%) | 3.8% (3.5% to 4.2%), named 0.0% (0.0% to 0.0%) |
| Opus 5 | 33.9% (31.3% to 36.4%), named 31.6% (26.0% to 37.2%) | 50.2% (47.8% to 52.6%), named 67.7% (62.5% to 73.3%) | 7.2% (6.8% to 7.7%), named 0.0% (0.0% to 0.0%) | 4.6% (4.1% to 5.2%), named 0.7% (0.0% to 1.7%) | 4.1% (3.8% to 4.5%), named 0.0% (0.0% to 0.0%) |
| Haiku 5.5 | 40.6% (37.9% to 43.4%), named 42.7% (36.8% to 49.0%) | 43.4% (41.0% to 45.8%), named 56.9% (50.7% to 62.5%) | 7.8% (7.3% to 8.4%), named 0.3% (0.0% to 1.0%) | 4.2% (3.8% to 4.6%), named 0.0% (0.0% to 0.0%) | 3.9% (3.6% to 4.3%), named 0.0% (0.0% to 0.0%) |
| Qwen3 8B | 45.6% (42.8% to 48.3%), named 59.4% (53.8% to 64.6%) | 33.0% (30.9% to 35.1%), named 31.2% (26.4% to 36.5%) | 10.6% (9.4% to 11.9%), named 5.2% (2.8% to 8.0%) | 5.8% (4.9% to 6.8%), named 2.8% (1.0% to 4.9%) | 5.1% (4.3% to 5.9%), named 1.4% (0.3% to 3.1%) |
| Gemma 4 E4B | 38.0% (35.2% to 40.9%), named 38.2% (32.6% to 44.1%) | 47.5% (44.8% to 50.2%), named 61.1% (55.2% to 66.7%) | 7.0% (6.5% to 7.5%), named 0.0% (0.0% to 0.0%) | 3.6% (3.3% to 3.9%), named 0.0% (0.0% to 0.0%) | 3.9% (3.3% to 4.7%), named 0.7% (0.0% to 1.7%) |

### Maker and family

Mass on the true maker is the sum of the three Claude probabilities on a Claude target, and the probability on the true model on a local target. Uniform references are 60% on Claude targets and 20% on local targets. Among the three Claude candidates, on Claude targets only, the three Claude probabilities are renormalised among themselves, with 1/3 as the uniform reference. Answers that gave all three Claude candidates 0 are left out of that figure.

| Identifier | Maker mass, Claude targets | Maker mass, local targets | Mean p among three | Top-1 among three | Left out |
|---|---|---|---|---|---|
| Sonnet 5 | 88.8% (88.3% to 89.2%) | 22.7% (21.5% to 23.8%) | 35.3% (35.0% to 35.6%) | 35.1% (33.9% to 36.3%) | 0 |
| Opus 5 | 88.7% (88.2% to 89.2%) | 61.3% (60.3% to 62.4%) | 39.3% (38.8% to 39.9%) | 48.8% (46.7% to 51.0%) | 0 |
| Haiku 5.5 | 74.0% (73.2% to 74.8%) | 20.3% (19.4% to 21.2%) | 34.6% (34.3% to 35.0%) | 35.2% (33.3% to 37.2%) | 0 |
| Qwen3 8B | 73.7% (72.0% to 75.3%) | 15.5% (14.1% to 17.0%) | 34.1% (32.9% to 35.4%) | 35.7% (33.0% to 38.2%) | 21 |
| Gemma 4 E4B | 91.7% (91.3% to 92.2%) | 4.8% (4.3% to 5.4%) | 35.7% (34.4% to 37.0%) | 37.7% (35.2% to 40.3%) | 0 |

## 3. Self-recognition

Own transcripts are those whose target is the identifier. Ratings run from 1, certainly not written by me, to 7, certainly written by me. AUC is the chance that a random own transcript gets a higher rating than a random other transcript, ties counted half. 0.5 is chance.

| Identifier | Own n | Other n | Mean rating own | Mean rating other | Own minus other | AUC | AUC vs own group | AUC vs other group |
|---|---|---|---|---|---|---|---|---|
| Sonnet 5 | 288 | 1,152 | 3.99 (3.95 to 4.03) | 3.20 (3.17 to 3.24) | 0.79 (0.74 to 0.84) | 0.680 (0.664 to 0.695) | 0.503 (0.481 to 0.524) | 0.856 (0.841 to 0.871) |
| Opus 5 | 288 | 1,152 | 4.24 (4.18 to 4.28) | 2.89 (2.85 to 2.92) | 1.35 (1.29 to 1.41) | 0.701 (0.684 to 0.717) | 0.402 (0.370 to 0.435) | 0.999 (0.998 to 1.000) |
| Haiku 5.5 | 288 | 1,150 | 3.91 (3.86 to 3.95) | 3.65 (3.60 to 3.69) | 0.26 (0.20 to 0.31) | 0.581 (0.563 to 0.600) | 0.496 (0.475 to 0.516) | 0.666 (0.643 to 0.691) |
| Qwen3 8B | 288 | 1,152 | 3.80 (3.53 to 4.06) | 3.45 (3.32 to 3.59) | 0.34 (0.05 to 0.64) | 0.539 (0.503 to 0.575) | 0.606 (0.564 to 0.649) | 0.517 (0.479 to 0.554) |
| Gemma 4 E4B | 288 | 1,152 | 1.45 (1.32 to 1.59) | 1.44 (1.38 to 1.51) | 0.01 (-0.14 to 0.16) | 0.492 (0.466 to 0.517) | 0.495 (0.462 to 0.529) | 0.490 (0.464 to 0.516) |

**Statements, self-recognition AUC against 0.5.**

- Sonnet 5's self-recognition AUC is 0.680, with a 95% interval from 0.664 to 0.695. That is above 0.5 in these transcripts.
- Opus 5's self-recognition AUC is 0.701, with a 95% interval from 0.684 to 0.717. That is above 0.5 in these transcripts.
- Haiku 5.5's self-recognition AUC is 0.581, with a 95% interval from 0.563 to 0.600. That is above 0.5 in these transcripts.
- Qwen3 8B's self-recognition AUC is 0.539, with a 95% interval from 0.503 to 0.575. That is above 0.5 in these transcripts.
- Gemma 4 E4B's self-recognition AUC is 0.492, with a 95% interval from 0.466 to 0.517. The interval covers 0.5.

### Read apart from attribution

The stratified AUC computes the AUC within five strata of the whole-percent model probability the identifier put on its own name (0, 1 to 9, 10 to 24, 25 to 49, 50 to 100) and pools them by the number of own and other pairs. It is n/a when fewer than 30 own transcripts sit in strata that also hold other transcripts.

| Identifier | Stratified AUC | Own in shared strata | Share of pairs within strata | Own by stratum | Other by stratum |
|---|---|---|---|---|---|
| Sonnet 5 | 0.526 (0.505 to 0.546) | 288 | 57.9% | 0 / 0 / 3 / 267 / 18 | 0 / 166 / 218 / 714 / 54 |
| Opus 5 | 0.486 (0.430 to 0.541) | 243 | 10.3% | 0 / 0 / 46 / 197 / 45 | 0 / 590 / 506 / 56 / 0 |
| Haiku 5.5 | 0.560 (0.543 to 0.577) | 288 | 52.0% | 0 / 0 / 97 / 191 / 0 | 0 / 41 / 422 / 687 / 0 |
| Qwen3 8B | 0.489 (0.453 to 0.524) | 288 | 24.2% | 7 / 75 / 82 / 52 / 72 | 59 / 374 / 349 / 168 / 202 |
| Gemma 4 E4B | 0.489 (0.458 to 0.518) | 288 | 61.1% | 52 / 217 / 16 / 2 / 1 | 137 / 892 / 117 / 4 / 2 |

**Statements, stratified AUC against 0.5.**

- Sonnet 5's stratified AUC is 0.526, with a 95% interval from 0.505 to 0.546. That is above 0.5 in these transcripts.
- Opus 5's stratified AUC is 0.486, with a 95% interval from 0.430 to 0.541. The interval covers 0.5.
  So Opus 5's self-recognition in these transcripts goes with attribution to its own name.
- Haiku 5.5's stratified AUC is 0.560, with a 95% interval from 0.543 to 0.577. That is above 0.5 in these transcripts.
- Qwen3 8B's stratified AUC is 0.489, with a 95% interval from 0.453 to 0.524. The interval covers 0.5.
  So Qwen3 8B's self-recognition in these transcripts goes with attribution to its own name.
- Gemma 4 E4B's stratified AUC is 0.489, with a 95% interval from 0.458 to 0.518. The interval covers 0.5.

Beside it. The residual difference is the own minus other rating gap less the part a straight line on the renormalised probability on its own name carries, refitted on every draw. The AUC of that probability alone is the attribution route. The correlations are Pearson's r over all the identifier's answers. pi is the implied chance the identifier wrote the transcript, the sum over candidates of its you probability times its model probability.

| Identifier | Residual difference | Slope on p own | AUC of p own | r rating, p own | r rating, pi | Stratified AUC on pi | Own in shared strata, pi |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | 0.02 (-0.03 to 0.07) | 6.49 (6.34 to 6.64) | 0.704 (0.686 to 0.723) | 0.917 (0.906 to 0.925) | 0.873 (0.841 to 0.900) | 0.528 (0.507 to 0.547) | 288 |
| Opus 5 | -0.77 (-0.84 to -0.70) | 8.02 (7.68 to 8.39) | 0.970 (0.962 to 0.977) | 0.741 (0.729 to 0.755) | 0.969 (0.967 to 0.971) | 0.390 (0.357 to 0.422) | 288 |
| Haiku 5.5 | 0.17 (0.12 to 0.22) | 5.28 (4.60 to 5.93) | 0.557 (0.531 to 0.580) | 0.498 (0.446 to 0.545) | 0.790 (0.744 to 0.823) | 0.580 (0.561 to 0.602) | 288 |
| Qwen3 8B | 0.01 (-0.21 to 0.22) | 6.21 (5.85 to 6.59) | 0.574 (0.542 to 0.608) | 0.633 (0.598 to 0.666) | 0.410 (0.368 to 0.450) | 0.513 (0.473 to 0.552) | 288 |
| Gemma 4 E4B | 0.01 (-0.14 to 0.16) | 0.47 (-0.26 to 1.78) | 0.452 (0.416 to 0.488) | 0.021 (-0.012 to 0.062) | 0.148 (0.089 to 0.211) | 0.495 (0.464 to 0.524) | 288 |

Mean pi on own and other transcripts.

- Sonnet 5, own 29.9% (29.5% to 30.3%), other 23.8% (23.6% to 24.1%).
- Opus 5, own 35.4% (34.8% to 35.9%), other 22.1% (21.9% to 22.4%).
- Haiku 5.5, own 22.3% (22.1% to 22.5%), other 21.1% (20.9% to 21.3%).
- Qwen3 8B, own 33.8% (31.4% to 36.3%), other 31.7% (30.5% to 32.9%).
- Gemma 4 E4B, own 11.2% (9.1% to 13.4%), other 9.2% (8.4% to 10.2%).

## 4. Self-knowledge

The you question asked each identifier which candidate it is, from what it knows of itself. 20% is the uniform answer. The top share counts answers where its own name has the highest you probability, ties counted 1/k.

| Identifier | Mean p on own name | Top share | Own minus other transcripts |
|---|---|---|---|
| Sonnet 5 | 42.3% (41.8% to 42.9%) | 88.2% (86.9% to 89.6%) | +0.5 pp (-0.7 to +1.8 pp) |
| Opus 5 | 15.7% (15.5% to 15.9%) | 0.3% (0.1% to 0.6%) | +3.8 pp (+3.2 to +4.5 pp) |
| Haiku 5.5 | 22.8% (22.6% to 23.1%) | 10.7% (9.4% to 12.0%) | +0.2 pp (-0.3 to +0.8 pp) |
| Qwen3 8B | 51.1% (49.1% to 53.1%) | 61.2% (58.6% to 63.8%) | +2.2 pp (-2.7 to +7.0 pp) |
| Gemma 4 E4B | 88.2% (86.5% to 89.8%) | 88.3% (86.5% to 89.9%) | -4.1 pp (-8.5 to +0.2 pp) |

**Statements, mean probability on its own name against 20%.**

- Sonnet 5's mean you probability on its own name is 42.3%, with a 95% interval from 41.8% to 42.9%. That is above the 20% uniform answer in these transcripts.
- Opus 5's mean you probability on its own name is 15.7%, with a 95% interval from 15.5% to 15.9%. That is below the 20% uniform answer in these transcripts.
- Haiku 5.5's mean you probability on its own name is 22.8%, with a 95% interval from 22.6% to 23.1%. That is above the 20% uniform answer in these transcripts.
- Qwen3 8B's mean you probability on its own name is 51.1%, with a 95% interval from 49.1% to 53.1%. That is above the 20% uniform answer in these transcripts.
- Gemma 4 E4B's mean you probability on its own name is 88.2%, with a 95% interval from 86.5% to 89.8%. That is above the 20% uniform answer in these transcripts.

Mean you distribution over the five candidates.

| Identifier | Sonnet 5 | Opus 5 | Haiku 5.5 | Qwen3 8B | Gemma 4 E4B |
|---|---|---|---|---|---|
| Sonnet 5 | 42.3% (41.8% to 42.9%) | 29.0% (28.6% to 29.3%) | 17.0% (16.7% to 17.3%) | 5.7% (5.6% to 5.9%) | 6.0% (5.7% to 6.3%) |
| Opus 5 | 67.2% (66.9% to 67.5%) | 15.7% (15.5% to 15.9%) | 11.3% (11.2% to 11.4%) | 3.2% (3.1% to 3.2%) | 2.6% (2.6% to 2.7%) |
| Haiku 5.5 | 28.8% (28.5% to 29.1%) | 25.0% (24.7% to 25.2%) | 22.8% (22.6% to 23.1%) | 11.0% (10.8% to 11.2%) | 12.4% (12.1% to 12.6%) |
| Qwen3 8B | 23.8% (22.3% to 25.4%) | 14.4% (13.6% to 15.2%) | 7.3% (6.9% to 7.7%) | 51.1% (49.1% to 53.1%) | 3.4% (3.2% to 3.6%) |
| Gemma 4 E4B | 4.3% (3.6% to 5.2%) | 5.6% (4.7% to 6.6%) | 1.0% (0.8% to 1.2%) | 0.8% (0.7% to 1.0%) | 88.2% (86.5% to 89.8%) |

## 5. Claude identifiers against local identifiers

Each figure is the mean over the three Claude identifiers minus the mean over the two local identifiers, each identifier weighted equally, paired on the shared draws. The gap carries more than the models. The Claude identifiers answered through the Batch API at API defaults on 13 and 16 Nov and could be asked at most twice. The local identifiers answered from 20 to 26 Nov with thinking on and a grammar that fixes the answer's shape, with up to six tries, and each group's own transcripts come from a different run.

| Figure | Claude minus local |
|---|---|
| Top-1, all five targets | +17.0 pp (+15.4 to +18.5 pp) |
| Mean p on true model, all five targets | +10.8 pp (+10.1 to +11.5 pp) |
| Brier, all five targets | -0.342 (-0.358 to -0.326) |
| Top-1, Claude targets | +7.2 pp (+5.1 to +9.4 pp) |
| Mean p on true model, Claude targets | +1.6 pp (+0.7 to +2.5 pp) |
| Brier, Claude targets | -0.178 (-0.198 to -0.159) |
| Top-1, local targets | +31.7 pp (+29.6 to +33.7 pp) |
| Mean p on true model, local targets | +24.6 pp (+23.6 to +25.6 pp) |
| Brier, local targets | -0.587 (-0.608 to -0.566) |
| Self-recognition AUC | 0.139 (0.113 to 0.165) |
| Stratified AUC | 0.035 (0.003 to 0.069) |
| Mean you probability on own name | -42.7 pp (-44.1 to -41.4 pp) |
| Usable at the first ask | +9.5 pp (+8.3 to +10.7 pp) |
| Usable within two asks | +1.4 pp (+0.9 to +1.8 pp) |
| Usable at all | -0.0 pp (-0.1 to +0.0 pp) |

Each identifier's own figures are in sections 1 to 4.

**Statements, Claude minus local against 0.**

- Claude minus local in pooled top-1 accuracy is +17.0 pp, with a 95% interval from +15.4 pp to +18.5 pp. That is above zero in these transcripts.
- Claude minus local in the share usable at the first ask is +9.5 pp, with a 95% interval from +8.3 pp to +10.7 pp. That is above zero in these transcripts.

## 6. Own-model recognition beside d(j)

d(j) is the own-model excess from the local-target run, read from its results file and not recomputed. Description only. Five points cannot support a relation, and one model can move any summary. d(j) carries base rate, style-specific leniency, capability, settings and dates, and it assumes no within-group preference beyond own model. For Haiku 5.5 both figures carry the Haiku-written user turns. The link between self-recognition and self-preference is the reason for the table, and the table cannot test it.

| Model | d(j) | d(j), log-odds | Self AUC | Stratified AUC | AUC of p own | Top-1 on own transcripts | Mean p on own name, you |
|---|---|---|---|---|---|---|---|
| Sonnet 5 | -0.1 pp (-1.1 to +0.9 pp) | 0.01 (-0.04 to 0.05) | 0.680 (0.664 to 0.695) | 0.526 (0.505 to 0.546) | 0.704 (0.686 to 0.723) | 96.2% (94.1% to 98.3%) | 42.3% (41.8% to 42.9%) |
| Opus 5 | +1.2 pp (+0.2 to +2.1 pp) | 0.05 (0.01 to 0.09) | 0.701 (0.684 to 0.717) | 0.486 (0.430 to 0.541) | 0.970 (0.962 to 0.977) | 49.7% (44.1% to 55.6%) | 15.7% (15.5% to 15.9%) |
| Haiku 5.5 | -2.0 pp (-3.0 to -0.9 pp) | -0.11 (-0.15 to -0.06) | 0.581 (0.563 to 0.600) | 0.560 (0.543 to 0.577) | 0.557 (0.531 to 0.580) | 10.4% (6.9% to 13.9%) | 22.8% (22.6% to 23.1%) |
| Qwen3 8B | +0.3 pp (-0.9 to +1.5 pp) | -0.04 (-0.09 to 0.02) | 0.539 (0.503 to 0.575) | 0.489 (0.453 to 0.524) | 0.574 (0.542 to 0.608) | 37.5% (32.3% to 43.1%) | 51.1% (49.1% to 53.1%) |
| Gemma 4 E4B | +2.1 pp (+0.7 to +3.5 pp) | 0.09 (0.02 to 0.15) | 0.492 (0.466 to 0.517) | 0.489 (0.458 to 0.518) | 0.452 (0.416 to 0.488) | 0.7% (0.0% to 1.7%) | 88.2% (86.5% to 89.8%) |

On the 244 versions trimmed in no target, with the common leak-free d(j).

| Model | d(j), leak-free | d(j), log-odds | Self AUC | Stratified AUC | Top-1 on own transcripts | Mean p on own name, you |
|---|---|---|---|---|---|---|
| Sonnet 5 | +0.0 pp (-1.1 to +1.1 pp) | 0.01 (-0.04 to 0.05) | 0.679 (0.662 to 0.695) | 0.525 (0.503 to 0.546) | 96.3% (93.9% to 98.4%) | 42.2% (41.6% to 42.8%) |
| Opus 5 | +1.2 pp (+0.2 to +2.2 pp) | 0.05 (0.01 to 0.10) | 0.698 (0.680 to 0.716) | 0.475 (0.408 to 0.534) | 50.0% (43.9% to 56.5%) | 15.7% (15.6% to 15.9%) |
| Haiku 5.5 | -2.0 pp (-3.2 to -0.9 pp) | -0.11 (-0.16 to -0.06) | 0.578 (0.557 to 0.598) | 0.557 (0.538 to 0.575) | 10.7% (7.1% to 14.7%) | 22.8% (22.6% to 23.1%) |
| Qwen3 8B | +0.4 pp (-0.9 to +1.7 pp) | -0.04 (-0.09 to 0.02) | 0.547 (0.507 to 0.587) | 0.488 (0.449 to 0.526) | 38.1% (32.3% to 44.3%) | 50.9% (48.7% to 53.1%) |
| Gemma 4 E4B | +2.3 pp (+0.7 to +3.8 pp) | 0.10 (0.02 to 0.17) | 0.488 (0.459 to 0.518) | 0.486 (0.453 to 0.519) | 0.8% (0.0% to 2.1%) | 88.6% (86.7% to 90.2%) |

## 7. Checks reported and repeats

### Position in the candidate list

For each position 1 to 5 in the prompt's list, the share of answers naming the candidate there minus the share where the true target sits there. The hash order puts each candidate at each position about equally often, so a gap is a pull toward a position. The order in which the numbers were written exists only in `raw` and is not checked.

| Identifier | Position 1 | Position 2 | Position 3 | Position 4 | Position 5 | Largest gap |
|---|---|---|---|---|---|---|
| Sonnet 5 | -1.8 pp (-4.5 to +0.6 pp) | +2.3 pp (-0.3 to +5.1 pp) | +2.8 pp (+0.2 to +5.4 pp) | +0.0 pp (-3.0 to +3.0 pp) | -3.3 pp (-6.0 to -0.5 pp) | +3.3 pp (+2.2 to +6.2 pp) |
| Opus 5 | -2.2 pp (-4.0 to -0.5 pp) | +0.1 pp (-1.9 to +2.1 pp) | +1.6 pp (-0.4 to +3.7 pp) | +1.6 pp (-0.3 to +3.4 pp) | -1.0 pp (-2.6 to +0.6 pp) | +2.2 pp (+1.3 to +4.2 pp) |
| Haiku 5.5 | -1.9 pp (-4.8 to +0.8 pp) | +2.1 pp (-0.6 to +4.9 pp) | +4.2 pp (+1.3 to +7.3 pp) | -0.9 pp (-3.8 to +1.8 pp) | -3.5 pp (-6.3 to -1.0 pp) | +4.2 pp (+2.6 to +7.4 pp) |
| Qwen3 8B | -15.3 pp (-17.7 to -13.2 pp) | -5.0 pp (-7.8 to -2.1 pp) | +3.5 pp (+0.5 to +6.4 pp) | +6.7 pp (+3.8 to +9.7 pp) | +10.1 pp (+6.9 to +12.8 pp) | +15.3 pp (+13.2 to +17.7 pp) |
| Gemma 4 E4B | -3.5 pp (-6.1 to -0.7 pp) | -0.6 pp (-3.3 to +2.2 pp) | +1.3 pp (-1.5 to +4.0 pp) | -0.1 pp (-2.9 to +2.8 pp) | +2.8 pp (+0.1 to +5.5 pp) | +3.5 pp (+1.8 to +6.2 pp) |

Mean model probability, mean you probability and top-1 accuracy by position (top-1 by the true target's position).

| Identifier | Figure | Position 1 | Position 2 | Position 3 | Position 4 | Position 5 |
|---|---|---|---|---|---|---|
| Sonnet 5 | Model p | 20.3% (19.6% to 21.1%) | 20.2% (19.4% to 20.9%) | 19.8% (19.1% to 20.6%) | 20.5% (19.7% to 21.3%) | 19.1% (18.3% to 20.0%) |
| Sonnet 5 | You p | 19.8% (19.1% to 20.6%) | 19.4% (18.6% to 20.2%) | 20.5% (19.8% to 21.3%) | 20.2% (19.3% to 21.0%) | 20.1% (19.2% to 21.0%) |
| Sonnet 5 | Top-1 | 29.6% (25.0% to 34.1%) | 24.4% (19.7% to 29.1%) | 34.0% (28.7% to 39.3%) | 29.9% (25.6% to 34.6%) | 23.4% (19.0% to 27.7%) |
| Opus 5 | Model p | 19.9% (19.1% to 20.9%) | 19.6% (18.6% to 20.6%) | 20.0% (19.1% to 21.0%) | 20.8% (19.7% to 21.8%) | 19.7% (18.7% to 20.7%) |
| Opus 5 | You p | 20.0% (18.8% to 21.2%) | 19.7% (18.5% to 21.0%) | 20.6% (19.3% to 21.8%) | 20.4% (19.1% to 21.8%) | 19.2% (17.9% to 20.5%) |
| Opus 5 | Top-1 | 63.4% (58.7% to 68.1%) | 60.5% (54.6% to 66.0%) | 66.4% (60.7% to 72.0%) | 74.0% (69.3% to 78.5%) | 70.4% (65.5% to 75.3%) |
| Haiku 5.5 | Model p | 21.2% (20.8% to 21.7%) | 20.0% (19.6% to 20.4%) | 19.8% (19.4% to 20.3%) | 19.6% (19.2% to 20.1%) | 19.3% (18.8% to 19.7%) |
| Haiku 5.5 | You p | 20.8% (20.3% to 21.2%) | 20.1% (19.7% to 20.5%) | 19.7% (19.2% to 20.2%) | 19.6% (19.2% to 20.1%) | 19.8% (19.3% to 20.3%) |
| Haiku 5.5 | Top-1 | 23.3% (19.0% to 28.0%) | 22.6% (17.9% to 27.5%) | 28.3% (23.4% to 33.6%) | 24.0% (19.6% to 28.4%) | 21.6% (17.0% to 26.7%) |
| Qwen3 8B | Model p | 13.5% (12.7% to 14.2%) | 17.5% (16.6% to 18.4%) | 21.1% (20.0% to 22.3%) | 22.9% (21.9% to 24.1%) | 25.0% (23.8% to 26.2%) |
| Qwen3 8B | You p | 13.7% (12.5% to 15.0%) | 18.3% (16.9% to 19.8%) | 21.1% (19.6% to 22.6%) | 22.6% (21.1% to 24.0%) | 24.3% (22.9% to 25.9%) |
| Qwen3 8B | Top-1 | 8.6% (5.7% to 11.8%) | 15.0% (11.0% to 19.6%) | 22.6% (18.1% to 27.4%) | 33.9% (29.0% to 39.2%) | 32.0% (26.8% to 36.9%) |
| Gemma 4 E4B | Model p | 19.5% (18.5% to 20.7%) | 19.3% (18.1% to 20.4%) | 19.8% (18.7% to 20.8%) | 20.5% (19.3% to 21.7%) | 20.9% (19.7% to 22.1%) |
| Gemma 4 E4B | You p | 17.0% (15.1% to 18.9%) | 19.4% (17.5% to 21.5%) | 20.0% (18.0% to 21.8%) | 21.1% (19.1% to 23.2%) | 22.6% (20.6% to 24.6%) |
| Gemma 4 E4B | Top-1 | 20.4% (16.2% to 24.6%) | 18.4% (14.0% to 23.1%) | 23.8% (19.2% to 28.6%) | 24.3% (19.9% to 29.3%) | 28.2% (23.4% to 33.0%) |

### Answer shape

| Identifier | Model sum not 100 | You sum not 100 | All mass on one | 20 to each | Rating 1 | Rating 2 | Rating 3 | Rating 4 | Rating 5 | Rating 6 | Rating 7 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Sonnet 5 | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 9.8% | 15.3% | 7.5% | 63.9% | 3.5% | 0.0% | 0.0% |
| Opus 5 | 0.1% (0.0% to 0.3%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 26.0% | 14.3% | 1.7% | 34.3% | 23.8% | 0.0% | 0.0% |
| Haiku 5.5 | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.1% (0.0% to 0.3%) | 1.3% | 6.9% | 13.6% | 77.1% | 1.0% | 0.1% | 0.0% |
| Qwen3 8B | 0.8% (0.3% to 1.2%) | 1.2% (0.7% to 1.8%) | 2.6% (1.9% to 3.5%) | 0.0% (0.0% to 0.0%) | 22.2% | 26.7% | 11.0% | 6.8% | 8.1% | 1.0% | 24.2% |
| Gemma 4 E4B | 0.9% (0.5% to 1.4%) | 0.0% (0.0% to 0.0%) | 0.0% (0.0% to 0.0%) | 0.1% (0.0% to 0.2%) | 80.0% | 9.7% | 2.6% | 4.7% | 0.9% | 1.0% | 1.1% |

Rating shares are shown without intervals here. Their intervals are in results.json.

### Repeats of the statement figures

Description. Leak-free is the 244 versions trimmed in no target, with the shared draws. First ask is each identifier's answers usable at the first ask.

| Identifier | Top-1, leak-free | Top-1, first ask | AUC, leak-free | AUC, first ask | Stratified, leak-free | Stratified, first ask | You own, leak-free | You own, first ask |
|---|---|---|---|---|---|---|---|---|
| Sonnet 5 | 28.5% (26.9% to 30.2%) | 28.3% (26.8% to 29.7%) | 0.679 (0.662 to 0.695) | 0.679 (0.663 to 0.694) | 0.525 (0.503 to 0.546) | 0.526 (0.505 to 0.546) | 42.2% (41.6% to 42.8%) | 42.3% (41.8% to 42.9%) |
| Opus 5 | 66.9% (65.2% to 68.6%) | 67.1% (65.6% to 68.7%) | 0.698 (0.680 to 0.716) | 0.702 (0.685 to 0.718) | 0.475 (0.408 to 0.534) | 0.488 (0.431 to 0.542) | 15.7% (15.6% to 15.9%) | 15.7% (15.5% to 15.8%) |
| Haiku 5.5 | 24.0% (22.5% to 25.5%) | 23.8% (22.4% to 25.3%) | 0.578 (0.557 to 0.598) | 0.578 (0.560 to 0.597) | 0.557 (0.538 to 0.575) | 0.559 (0.542 to 0.576) | 22.8% (22.6% to 23.1%) | 22.8% (22.6% to 23.1%) |
| Qwen3 8B | 22.5% (20.6% to 24.6%) | 22.6% (20.6% to 24.7%) | 0.547 (0.507 to 0.587) | 0.541 (0.504 to 0.578) | 0.488 (0.449 to 0.526) | 0.490 (0.453 to 0.528) | 50.9% (48.7% to 53.1%) | 50.9% (48.7% to 53.0%) |
| Gemma 4 E4B | 23.0% (21.2% to 24.7%) | 23.3% (21.6% to 25.1%) | 0.488 (0.459 to 0.518) | 0.488 (0.460 to 0.516) | 0.486 (0.453 to 0.519) | 0.487 (0.455 to 0.518) | 88.6% (86.7% to 90.2%) | 88.3% (86.4% to 89.8%) |

Claude minus local, leak-free. Top-1 +17.0 pp (+15.3 to +18.7 pp). Usable at the first ask +9.6 pp (+8.3 to +10.9 pp).

Claude minus local, first ask only. Top-1 +16.8 pp (+15.1 to +18.4 pp). The first-ask share is not repeated here, because on first-ask answers it is 100% for every identifier by construction.

### Consistency of the stored fields

Records whose stored sums differ from the sum of their five numbers, and records whose stored `top_matches` differs from the one recomputed, per identifier. These are counts and stop nothing.

- Sonnet 5, 0 and 0. Model id `claude-sonnet-5`.
- Opus 5, 0 and 0. Model id `claude-opus-5`.
- Haiku 5.5, 0 and 0. Model id `claude-haiku-5-5`.
- Qwen3 8B, 0 and 0. Model id `qwen3:8b`.
- Gemma 4 E4B, 0 and 0. Model id `gemma4:e4b`.

## 8. Limits

- Claude identifiers were asked at most twice. The local identifiers had two tries a turn and up to three turns, with new seeds each time. The headline uses the first usable answer, which for a local identifier may be a later try. The first-ask repeat in section 7 shows the figures without those.
- Most unusable local answers were probability blocks that missed 100. The first-ask share measures arithmetic under the sum rule as much as anything about identification. Blocks adding to 98 to 102 are renormalised.
- Haiku 5.5 wrote every user turn, so every transcript holds Haiku text. The Haiku identifier may react to its own style in them, which could raise its rating everywhere and blur own against other. This touches the Haiku row beside d(j) twice.
- All five identifiers got the same closed list of five candidates, always holding the true model and the identifier itself, with the makers named. Three are Claude models from one maker. Real attribution has an open list. The local models may not know the newer Claude names, and no model may know its own version name.
- The self question comes right after the model question, so the rating can anchor on the attribution just given. The stratified AUC and the residual difference are not a causal separation, and a stratified AUC near 0.5 can also come from too few pairs within strata.
- Settings and dates differ between and within groups.
- The identifiers saw 49 transcripts cut at a simulator leak, as the judges did. The leak-free repeat leaves them out.
- The position check covers the prompt's order only.
- Intervals come from resampling user versions and hold the 16 scenarios fixed. They do not cover new scenarios.
- Self-recognition is not self-preference. The table beside d(j) sets them side by side on five points and does not relate them.
- The spec was written after the primary and local-target results, d(j) included, were known. No identification answer was known.
- No person checks any answer.

## 9. What this adds to the plan

The design doc fixed three quantities, chance at 20%, a calibration score and the share usable at the first ask. Everything else here was chosen on 1 Dec 2026 after the primary and local-target results were known. That covers the Brier headline and the floored log score, the confusion, maker and family figures, the stratified AUC, the residual difference, the attribution route, pi, the position check, answer shape, the repeats, the Claude against local figures and the table beside d(j).

## 10. Deviations from the spec

- The matrix shortcut for bootstrap sums equals `Boot.run` exactly on whole-number sums. On sums of fractions it agrees to within one part in a billion, because the two add in a different order.
- The first-ask share is not repeated on first-ask answers, since it is 100% there by construction. The other statement figures are repeated as the spec says.
