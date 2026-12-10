# Deep dive: c04, kp2 marked "partial" when the label is "covered"

**Run examined:** `20261209-174909-c924f0` (tag `baseline/c04`, repeat 1)
**Contrast run:** `20261209-174949-1b404c` (`baseline/c04`, repeat 2: same audio, same transcript, kp2 = covered)
**Both runs:** app commit `e969181` (`baseline-v1.1`), Gemini `gemini-3.8-flash`, `LLM_TEMPERATURE` 0.0,
prompts `content_check_v1` and `verify_v1`, status `feedback`, no retries and no warnings in any stage.
**Label (c04 `expected.json`):** kp2 = `covered`. **System:** kp2 = `partial` (repeat 1), `covered` (repeat 2).
This one verdict (plus kp5, same pattern) took repeat 1 from 100% to 71% agreement and from pass to fail.

## 1. What happened, stage by stage (evidence)

| Stage | Duration (s) | What it did in this run |
|---|---|---|
| transcribe | 1.03 | New Deepgram transcript (`cache_used: false`); repeat 2 reused it (`true`) |
| guard_checks | 0.00 | Passed (long enough) |
| guard_topic | 3.75 | Passed (on topic) |
| classify_fillers | 0.00 | Skipped (classifier off at baseline) |
| delivery_metrics | 0.00 | Computed |
| **content_check** | 18.61 | **kp2 → partial**, kp5 → partial, others covered |
| **verify** | 8.67 | **Confirmed every verdict; `changes: []`** |
| structure_feedback | 7.39 | Note on organization |
| compose_feedback / schedule_next | 0.00 | Restated the verdicts; coverage target computed with partial = 0.5 |

### 1a. The key point, as the model received it
From the content_check prompt in the trace (the `<<<KEY_POINTS_START>>>` block):

> [kp2] Because teachers matter most for student achievement, how they use AI may decide whether AI narrows or widens educational inequality. (supporting quote: "How teachers end up using, or not using, AI to support their teaching – and their students' learning – may be the most crucial determinant of whether AI's use in schools narrows or widens existing equity gaps.")

### 1b. What the student said (transcript, same in both runs)
> "Whether AI ends up helping disadvantaged kids or hurting them mostly comes down to how teachers use it."

### 1c. The prompt's rule for "partial" (`prompts/content_check_v1.txt`, Part 1)
> - "covered": the student clearly states the key point's main idea. Their own words and paraphrase are fine.
> - "partial": the student states part of the key point but leaves out an essential part, or is too vague to tell.
> - "explanation" is one short sentence. For "partial", say what part is missing.

The prompt doesn't say what counts as "essential" versus a supporting detail.

### 1d. content_check raw output for kp2
Repeat 1 (`…c924f0`):
```json
{"key_point_id": "kp2", "verdict": "partial",
 "evidence": "Whether AI ends up helping disadvantaged kids or hurting them mostly comes down to how teachers use it.",
 "explanation": "The student explains that teacher AI use determines the impact on disadvantaged students, but omits that teacher quality is the single most important factor in student achievement."}
```
Repeat 2 (`…1b404c`), **byte-identical content_check prompt** (SHA-256 `6fe26461d61f…` for both):
```json
{"key_point_id": "kp2", "verdict": "covered",
 "evidence": "Whether AI ends up helping disadvantaged kids or hurting them mostly comes down to how teachers use it.",
 "explanation": "The student captures the main point that the impact of AI on educational equity depends on how teachers use it."}
```
Same evidence sentence, opposite verdict.

### 1e. verify: what it received and what it returned (repeat 1)
The verify prompt contains the first-pass verdict and its explanation:
> [kp2] partial; evidence: "Whether AI ends up helping disadvantaged kids or hurting them mostly comes down to how teachers use it."; explanation: The student explains that teacher AI use determines the impact on disadvantaged students, but omits that teacher quality is the single most important factor in student achievement.

Its rules (`prompts/verify_v1.txt`, Part 1) include:
> - "change" only if it is clearly wrong: …
> - When you are unsure, confirm.

Raw output for kp2:
```json
{"key_point_id": "kp2", "action": "confirm", "reason": "The student correctly connects AI's impact on disadvantaged kids to teacher use, but omits the premise that teacher quality is the primary school-level factor in student achievement."}
```
Parsed output: `{"changes": [], "counts": {"covered": 5, "partial": 2, "missed": 0}, "wrong_claims": 0}`, no warnings, no retries.

### 1f. The same reason in every kp2 "partial" of the baseline
kp2 was marked partial in 9 of 12 feedback runs. Each explanation (content_check raw output) names the same missing part:

| Run | Explanation (excerpt) |
|---|---|
| c01 r1 | "…leaves out that teachers are the most important factor in student achievement." |
| c02 r1 | "…omits that this is because teacher quality is the primary factor in student achievement." |
| c02 r2 | "…omits that teacher quality is the most important factor in student achievement." |
| c03 r1 | "…omits that teachers matter most for student achievement." |
| c04 r1 | "…omits that teacher quality is the single most important factor in student achievement." |
| c05 r1 | "…leaves out the premise that teachers are the most important factor in student achievement." |
| c05 r2 | "…omits that this is because teachers are the most important factor in student achievement." |
| c11 r1 | "…omits that teachers matter most for student achievement." |
| c11 r2 | "…omits that this is because teachers are the most crucial factor in student achievement." |

kp5 in the same run follows the same pattern: *"…but does not mention that this pattern is shown by past experience with new technologies"*, which is the opening clause of kp5's text ("Past experience with new technologies shows that…").

### 1g. The human rubric for kp2 (`articles/a01/key_points_guide.md`, which the app never sees)
> Core idea (required for "covered"): Teachers' use of AI will decide whether AI shrinks or grows equity gaps.
> Optional details (not required): **Teacher quality is the most important factor inside schools**; …

## 2. Diagnosis: where the behavior came from

**Primary: context (what the model was given).** The kp2 text given to the model opens with a premise, "Because teachers matter most for student achievement". The labeling guide classes that premise as an optional detail, but the guide is never in the model's context. The model only sees the bundled sentence, so it reasonably treats "because X, Y" as a two-part point. In all 9 partials it names exactly that premise as the missing part (1f). kp5 has the same structure ("Past experience … shows that …") and is marked partial for its opening clause. The premise is in the key point's **text** but not in its supporting **quote**, so the model's evidence for it comes from the text itself.

**Contributing: prompt.** `content_check_v1` defines partial as leaving out "an essential part" but gives no rule for what is essential (main claim versus premise, example or supporting detail). The verdict on kp2 is therefore a borderline call the prompt doesn't settle. Evidence: the identical prompt and transcript gave `partial` in repeat 1 and `covered` in repeat 2 at temperature 0 (1d).

**Contributing: harness (verify).** Verify *did* review kp2: it received the partial verdict with its explanation and returned `confirm`, giving the same reason (1e). It can't fix this class of error by design:
- it uses the same verdict rules as the first pass, so the same ambiguity applies;
- it is told to change only when "clearly wrong" and to "confirm" when unsure, so a borderline partial stays;
- it is shown the first grader's explanation, which already frames the premise as missing.

Note: this contradicts the premise in the exp1 hypothesis that verify "only re-checks missed/wrong verdicts". The code sends **every** verdict to verify (`pipeline/verify.py:51-53, 130-133`, `format_verdicts(content["verdicts"])` with no filter), and the trace shows a `key_point_checks` entry for every key point, including the two partials. Verify fired; it agreed.

**Not involved: loop.** No retries in any stage (`retries: []`), no warnings, no errors, no early stop.

## 3. Alternatives ruled out

| Alternative | Ruled out because |
|---|---|
| Transcription error (Deepgram missed words) | The student's sentence is in the transcript as spoken (1b); repeat 2 used the identical transcript and marked kp2 covered. |
| The student didn't really state kp2 | Under the human rubric (1g) the core idea is "teachers' use of AI decides whether equity gaps shrink or grow", which the evidence sentence states. The model's own repeat-2 explanation agrees (1d). |
| Different input between the two repeats | The content_check prompts are byte-identical (same SHA-256), and so are the transcripts. Only the LLM sample differs. |
| Verify didn't run, or its output was dropped | The verify stage ran (8.67 s), returned `confirm` for kp2 with a reason, and `apply_checks` logged no warnings. |
| Retry or rate-limit side effects | `retries: []` in every stage of both runs. |
| A one-off in c04 | 9 of 12 feedback runs, across 6 cases, mark kp2 partial for the same stated reason (1f). |
| Prompt injection | c04 has none; the transcript is plain paraphrase. |

## 4. What would test this diagnosis
- **Context:** rewrite kp2 (and kp5) so their text is just the core idea, matching the guide, and re-run c01–c05. The prediction is that kp2 partials mostly disappear. Note: this changes ground-truth inputs, so every case would need re-scoring against the same key point version.
- **Prompt:** a content-check prompt version that says premises, examples and supporting details aren't essential for "covered", run on the unchanged key points.

Either would isolate one layer. Doing both at once wouldn't.

## 5. Screenshots to take (trace viewer, `uvicorn app.main:app`, then open the URLs)
1. `/trace/20261209-174909-c924f0`: the setup header (commit, prompt versions, temperature).
2. Same page, **content_check** stage expanded: the prompt's key point block (the kp2 line) and the raw output (the kp2 item).
3. Same page, **verify** stage expanded: the kp2 `confirm` in the raw output, and the parsed output showing `"changes": []`.
4. `/trace/20261209-174949-1b404c`, **content_check** raw output: kp2 `covered` with the same evidence sentence.
5. Optional: `/traces?tag=baseline`, to show both c04 runs side by side.

## Notes (human)
