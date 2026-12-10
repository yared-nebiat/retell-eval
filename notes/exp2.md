# Experiment 2: context-aware filler classifier (`FILLER_CLASSIFIER_ENABLED=true`)

Command: `python harness/run_eval.py --suite exp2` (label `exp2-fillerclf`), cases c05, m0 and c01
(regression case), 2 repeats, app at `baseline-v1.1` (`e969181`). 6 of 6 runs completed, all on the cached
transcripts (the classifier doesn't change Deepgram settings, so transcripts are identical to the baseline).

**Pre-registration note:** no written hypothesis or success criterion was given for exp2 before it
ran. What *was* fixed beforehand:
- the pass rules (`filler_tolerance: 2` on c05 and m0, plus c05's other checks; m0's tolerance was set before exp2 ran);
- the c01 regression rule: any literal use labeled a filler is a regression, judged by hand.

The results are judged against those.

## Results

| Case | Hand count | Baseline fillers (err) | exp2 fillers (err) | Auto result baseline → exp2 |
|---|---|---|---|---|
| c05 | 13 | 5 (−8), both repeats | 11 (−2), both repeats | FAIL 0/2 → FAIL 0/2 (filler check now passes; fails on key points only) |
| m0 | 11 | 3 (−8), both repeats | 9 (−2), both repeats | FAIL 0/2 → **PASS 2/2** |
| c01 | not labeled | 0 | 0 | PASS 2/2 → PASS 2/2 |

exp2 filler counts by word (run 1; run 2 identical):
- c05: um 3, uh 2, like 2, you know 2, basically 1, so 1
- m0: um 2, uh 1, like 2, you know 2, basically 1, so 1

Pauses are unchanged: c05 3 (your 3), m0 2.

### Did it label the right words? (classify_fillers stage, quoted from the traces)
- **m0** (`20261209-181527-c7c897`, `…181620-e33f37`), identical decisions in both repeats:
  - Filler: opening "Um, [so]"; "[Basically,]"; "And, [like,]"; "[You know,] practice testing…".
  - Not filler: "It's [like] a mirage", "Looks [like] learning", "whether [you know] the material" (*"Used literally as a verb phrase denoting knowledge"*).
  - That matches your m0 breakdown: 2 of 4 "like", "basically" 1, opening "so" 1. Your 2 filler "you know" vs 1 literal also matches the trace's counts ("you know": 2).
  - **The whole remaining −2 is um/uh** that Deepgram never transcribed (um 2 vs your 3, uh 1 vs your 2). The classifier can't add words that aren't in the transcript.
- **c01 (regression check)**: 3 candidates in both repeats, all judged **not** filler:
  - "works [like] a thought partner": *"Used as a preposition meaning 'similar to'…"*
  - "brainstorming, [so] they feel less isolated": *"…a conjunction connecting a cause to a result"*
  - "[So] they argue that schools should…": *"…drawing a conclusion"*

  No literal use was labeled a filler. The `literal_word_labeled_filler_yes_no` column in
  `manual/exp2-fillerclf.csv` is yours to fill; the trace views to check are `/trace/20261209-181100-bfd41d`
  and `/trace/20261209-181258-b1c4de`.

## Side effects
- **WPM drops** because classified fillers are excluded from the word count: c05 105.1 → 95.0, m0
  126.8 → 115.7. Not scored (no WPM labels). m0 stays inside the app's 110–170 pace target; c05 moves
  further below it.
- c01 key point agreement went 86%/100% → 100%/100%. The classifier doesn't touch the content
  check's inputs, so this is LLM variation, not an effect of the change.
- c05 still fails on key points (kp2/kp3/kp5 partial), independent of this experiment.

## Bias check
- Same result on both repeats for every case (counts and decisions identical), so randomness isn't
  driving the filler numbers.
- The baseline pass (c01) still passes and shows no literal word labeled a filler.
- n is small: 2 filler-labeled recordings, 7 + 8 classifier decisions. Both were recorded by the same speaker.

**Result:** the classifier closes most of the filler gap (−8 → −2 on both recordings) and labeled
every like/you know/basically/so instance in m0 the way your hand count did. The remaining error is
Deepgram dropping um/uh, a transcription-layer limit this flag can't fix. Recommendation (your
decision): **keep**, with the caveat that the result rests on two recordings.
