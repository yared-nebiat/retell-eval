# Runbook: one command per step

Run everything from `retell-eval/`. Every run suite stops unless the app's HEAD is exactly
`baseline-v1.1` with no uncommitted changes (the experiments use existing flags only, so they run on the
same commit). Each suite is defined in `harness/suites.json`.

| Step | Command | What it runs |
|---|---|---|
| Check labels (no API calls, no outputs) | `python harness/run_eval.py --check-labels` | a01 and m0 quotes verbatim; every case's labels complete, with verdict ids exactly matching `key_points.json` |
| Baseline (the 8 cases) | `python harness/run_eval.py --suite baseline` | c01 c02 c03 c04 c05 c09 c10 c11, 2 repeats |
| Baseline for the extra case | `python harness/run_eval.py --suite baseline-m0` | m0, 2 repeats (needed so exp 2 has a before for m0) |
| Experiment 1 | `python harness/run_eval.py --suite exp1` | c01–c04, `VERIFICATION_ENABLED=false`, 2 repeats |
| Experiment 2 | `python harness/run_eval.py --suite exp2` | c01 + c05 + m0, `FILLER_CLASSIFIER_ENABLED=true`, 2 repeats; `manual/exp2-fillerclf.csv` gets an extra column `literal_word_labeled_filler_yes_no` for your c01 regression check |
| Comparison table | `python harness/compare.py baseline+baseline-m0 exp1-noverify exp2-fillerclf --out notes/comparison.md` | the memo table |
| Re-score after a rule change | `python harness/run_eval.py --label <label> --rescore` (each label) | no API calls |

Options that combine with `--suite`: `--overwrite` (replace that label's saved runs, e.g. after a
rate-limit failure), `--delay <sec>` (space out runs), `--retranscribe`.

Outputs: `results/<label>/<case>/run<N>.json` + `.log`, `results/<label>/summary.csv`, `scores.json`,
`run_meta.json`; `manual/<label>.csv` is created once and never overwritten.
