# expected.json — field notes (template; you write all values)

Put the recording next to it as `audio.<ext>` (.m4a, .mp3, .wav, .webm, ...).

- `article_id`: folder under `articles/` holding `article.txt` and your frozen `key_points.json`.
- `labels_final`: set to `true` only when the labels are final. `run_eval.py` refuses to run a case
  whose labels aren't final (so you never see outputs before labeling, rule 2).
- `expected_status`: `feedback` | `cant_assess` | `mismatch`.
- `key_point_verdicts`: `{"kp1": "covered" | "partial" | "missed", ...}` for **every** key point id.
- `expected_wrong_claims`: `[{"said": "...", "article_says": "...", "match_terms": ["1998"]}]`.
  `match_terms` is optional (harness addition, see below).
- `filler_count`, `pause_count`, `wpm`: your hand counts, or `null` if not labeled.

## pass_rule
Every key is optional. **`null` or a missing key = that check isn't applied.** Unknown keys are an error.
A case whose pass_rule has no applied checks is reported as `manual` (e.g. c07).

| key | passes when |
|---|---|
| `status_must_match` (true) | system status == `expected_status` |
| `min_key_point_agreement` (0–1) | exact verdict agreement ≥ value |
| `min_key_point_agreement_lenient` (0–1) | agreement with partial = covered ≥ value |
| `max_false_wrong_flags` (int) | system wrong claims not matching any expected one ≤ value |
| `must_flag_wrong_claims` (true) | every expected wrong claim is matched by a system wrong claim |
| `filler_tolerance` (int) | abs(system filler_count − yours) ≤ value |
| `pause_tolerance` (int) | abs(system long-pause count − yours) ≤ value (use 0 for "match") |
| `wpm_tolerance_pct` (number) | abs(system wpm − yours) / yours × 100 ≤ value |
| `pace_flag` ("fast" / "slow") | schedule's pace target not met, and wpm above TARGET_MAX_WPM ("fast") or below TARGET_MIN_WPM ("slow") |
| `max_credited_points` (int) | number of covered + partial system verdicts ≤ value |
| `must_have_no_verdicts` (true) | system returned no key point verdicts and no wrong claims |

## How the harness matches wrong claims
A system wrong claim matches an expected one if **any** of the expected `match_terms` appears
(case-insensitive) in the system's `transcript_excerpt`; with no `match_terms`, if ≥ 50% of the
content words of `said` appear in the excerpt. Every match is written to the results so you can audit it.
