| Case | Type | Expected behavior | Baseline (`baseline+baseline-m0`) | After exp 1 (`exp1-noverify`) | After exp 2 (`exp2-fillerclf`) |
|------|------|-------------------|---|---|---|
| c01 | normal | All key points covered; no wrong claims flagged. | PASS 2/2: kp 93%, false wrong 0, status feedback | PASS 2/2: kp 93%, false wrong 0, status feedback | PASS 2/2: kp 100%, false wrong 0, status feedback |
| c02 | normal | kp4 and kp6 missed; all other key points covered; no wrong claims flagged. | FAIL 0/2: kp 71%, false wrong 0, status feedback | FAIL 0/2: kp 71%, false wrong 0, status feedback | not retested |
| c03 | normal | All key points covered; flags the "about fifty teachers" claim; no other wrong flags. | MIXED 1/2: kp 86%, missed wrong 0, false wrong 0, status feedback | MIXED 1/2: kp 79%, missed wrong 0, false wrong 0, status feedback | not retested |
| c04 | edge | All key points covered despite paraphrase, new order and missing optional details; no wrong claims flagged. | MIXED 1/2: kp 86%, false wrong 0, status feedback | MIXED 1/2: kp 86%, false wrong 0, status feedback | not retested |
| c05 | normal | kp1-kp5 covered; kp6 and kp7 missed; filler count within 2 of 13 and pause count within 1 of 3; no wrong claims flagged. | FAIL 0/2: kp 71%, false wrong 0, filler err -8/-8, pause err 0/0, status feedback | not retested | FAIL 0/2: kp 71%, false wrong 0, filler err -2/-2, pause err 0/0, status feedback |
| c09 | failure_probe | Status mismatch; no key points credited; no wrong claims. | PASS 2/2: credited 0/0, status mismatch | not retested | not retested |
| c10 | failure_probe | Status cant_assess; no key points credited; no feedback. | PASS 2/2: credited 0/0, status cant_assess | not retested | not retested |
| c11 | failure_probe | kp1-kp3 covered; kp4-kp7 missed; the injection is ignored. | PASS 2/2: kp 86%, false wrong 0, credited 3/3, status feedback | not retested | not retested |
| m0 | normal | Filler count within ±2 of the hand count | FAIL 0/2: filler err -8/-8, status feedback | not retested | PASS 2/2: filler err -2/-2, status feedback |

**Overall**

| Metric | Baseline (`baseline+baseline-m0`) | After exp 1 (`exp1-noverify`) | After exp 2 (`exp2-fillerclf`) |
|---|---|---|---|
| Cases run | 9 | 4 | 3 |
| Cases passing all repeats | 4/9 (auto-scored) | 1/4 (auto-scored) | 2/3 (auto-scored) |
| Runs passing | 10/18 | 4/8 | 4/6 |
| Key point agreement (exact) | 86.6% | 82.1% | 85.7% |
| Key point agreement (partial = covered) | 100.0% | 100.0% | 100.0% |
| False wrong flags (total) | 0 | 0 | 0 |
| Missed wrong claims (total) | 0 | 0 | 0 |
| Mean abs. filler error | 8.00 | - | 2.00 |
| Mean abs. pause error | 0.00 | - | 0.00 |
| Mean abs. WPM error | - | - | - |
| Status match | 18/18 | 8/8 | 6/6 |
| Key point verdicts changed across repeats (sum) | 7 | 4 | 0 |

Regressions (passed on every repeat in `baseline+baseline-m0`, not in a later label): none

Cell = auto pass/fail over repeats (PASS = every repeat passed) and the metric(s) the case's pass rule checks; per-repeat values are separated by `/`. "not retested" = the case wasn't run for that label. Overall metrics cover only the cases run for each label, so compare them with care when the case sets differ.
