# Experiment 1: verification off (`VERIFICATION_ENABLED=false`)

```
EXPERIMENT 1: verify off
Observation: in the baseline (2026-12-09), verify made no changes in any of 12 feedback runs
  ("changes": []), while every content error was a covered point marked partial (kp2 in 9 runs,
  kp5 in 5, kp3 in 1). See notes/deep_dive.md (run 20261209-174909-c924f0).
Hypothesis (evaluator's, set before the run): verify never fired because it only re-checks
  missed/wrong verdicts; turning it off will not change verdict accuracy on c01–c04 but will cut latency.
Requested change: none to code; existing flag VERIFICATION_ENABLED=false, app at baseline-v1.1.
Retest plan: c01–c04 (c01 passed at baseline), repeats 2, same scoring.
Success criterion (set before the run): no drop in key-point agreement and no new false
  wrong/missed flags. If met, verify isn't earning its cost as designed.
```
Command: `python harness/run_eval.py --suite exp1` (label `exp1-noverify`). 8 of 8 runs completed, all at
commit `e969181`, all on cached transcripts (the same ones the baseline used), and verify recorded as
`"skipped": true, "reason": "VERIFICATION_ENABLED is false"` in every trace.

## Correction to the hypothesis's premise (found before the results were read)
Verify does **not** only re-check missed/wrong verdicts. The code sends every verdict
(`pipeline/verify.py:51-53, 130-133`), and the baseline traces have a `key_point_checks` entry for
every key point. On c04 r1 it reviewed kp2 = partial and returned `confirm` (see the deep dive). It
never changed anything because it uses the same verdict rules and is told "When you are unsure,
confirm." The prediction can still be tested; the stated reason for it is wrong.

## Results (c01–c04, 2 repeats each)

| Case | Baseline | exp1 (verify off) | Per-run agreement, baseline → exp1 |
|---|---|---|---|
| c01 | PASS 2/2 | PASS 2/2 | 86%, 100% → 86%, 100% |
| c02 | FAIL 0/2 | FAIL 0/2 | 71%, 71% → 71%, 71% |
| c03 | MIXED 1/2 | MIXED 1/2 | 71%, 100% → 86%, 71% |
| c04 | MIXED 1/2 | MIXED 1/2 | 71%, 100% → 71%, 100% |

| Criterion item | Baseline | exp1 | Met? |
|---|---|---|---|
| Key point agreement (exact), c01–c04 | 47/56 = 83.9% | 46/56 = 82.1% | **No, strictly**: one verdict worse (c03 kp5) |
| Agreement, partial = covered | 100% | 100% | Yes |
| False wrong flags | 0 | 0 | Yes |
| Missed wrong claims (c03's "about fifty teachers") | 0 (flagged 2/2) | 0 (flagged 2/2) | Yes |
| Covered or partial points marked missed | 0 | 0 | Yes |
| Case pass/fail | unchanged | unchanged | Yes, no regressions |

Every disagreement in both labels is still a covered point marked partial (kp2, kp5).

## Latency (from the traces, `harness/latency.py`, c01–c04, 8 runs each)

| Mean seconds | Baseline | exp1 |
|---|---|---|
| **Total run** | **52.3** | **52.9** |
| content_check | 30.6 | 39.5 |
| verify | 8.1 | 0.0 |
| structure_feedback | 9.1 | 9.5 |
| guard_topic | 3.9 | 3.9 |
| transcribe | 0.6 | 0.0 (all cached) |

Per-run totals, in seconds:
- Baseline: 109, 47, 42, 45, 55, 35, 39, 46. The 109 s run (c01 r1) had 1 Gemini retry.
- exp1: 44, 39, 30, 34, 64, 29, 157, 27. The 157 s run (c04 r1) had 2 retries, with the content check alone taking 146 s.

Excluding the two runs with retries, the mean goes 44.1 → 38.1 s; the median of all 8 goes 45.5 → 36.5 s.

## Reading the result (bias check)
- **Accuracy:** the strict criterion is missed by one verdict out of 56. This difference **can't come
  from removing verify**: in the baseline, verify changed nothing, so every baseline verdict was
  already the raw content-check verdict. The exp1 difference is content-check sampling. The same
  variation shows up inside the baseline itself (c03 flipped 2 verdicts between repeats on an identical
  prompt). Verdict accuracy is **unchanged within noise**.
- **Latency:** turning verify off removes about 8 s of LLM time per run (7–9 s in every baseline run). The
  mean total did **not** fall, because Gemini's response time varies a lot and two runs with retries
  dominate the mean. The median and the retry-free means are consistent with an ~6–9 s saving, but
  with 8 runs per side that is suggestive, not shown.
- Retest set included a baseline pass (c01): it still passes 2/2. No regressions.
- Both repeats agree with the conclusion: no case changed result.

**Verdict: inconclusive against the criterion as literally written (−1 verdict), and that −1 is
explainable as LLM variance. Verify is not earning its cost as designed:** in 12 baseline runs it
changed nothing and repeated the first grader's reasoning, at about 8 s and one extra LLM call per run. The
latency saving is plausible but not demonstrated by the mean.

Recommendation (your decision): **keep verify off for this rubric, or revise rather than delete it.**
A verify that could catch the observed error would need different instructions from the first pass
(for example, re-judge each partial against the core idea only, without seeing the first grader's
explanation). That would be a new experiment.
