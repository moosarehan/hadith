# Without reasoning, 2026-12-26

Same model and questions as the run below, all 60 questions, one run, `LLM_THINKING=false`.

| | With reasoning | Without, before the fixes | Without, after them |
|---|---|---|---|
| Correct route | 57 / 58 | 59 / 60 | 60 / 60 |
| Verified answer | 44 | 41 | 53 |
| Evidence only | 3 | 11 | 0 |
| Not found | 6 | 3 | 2 |
| Expected hadith shown | 32 / 45 | 32 / 45 | 30 / 45 |
| Modern topics: not found, or said to be only related | 10 / 10 | 6 / 10 | 8 / 10 |
| Named topics wrongly called only related | not recorded | 4 | 0 |

- "Verified answer" in the last column includes answers from which unverified sentences were removed.
- The fixes: repair feedback with the earlier draft and all problems at once, verified sentences are
  kept, lists are not taken for copies, the grader names the hadiths that mention the topic, and later
  search rounds grade only new hadiths.
- Five questions ran at once and waited for the limit of 35 calls a minute, so times are not given here.
- After this run the router prompt changed: rulings are recognised by code too, and Roman Urdu is translated for
  the English search. q41 is now treated as a hadith topic, not as a ruling.

# Evaluation, 2026-12-26

LLM `nvidia/nemotron-3.5-super-vl-120b-a12b`, embeddings `intfloat/multilingual-e5-small` (local), all six
books. The expected hadiths in `eval/questions.jsonl` are **not yet confirmed by a person**.

## Search

33 questions, Bukhari and Muslim only (the expected hadiths come from these two books).

| Setup | Recall@10 | MRR |
|---|---|---|
| Keyword only | 0.939 | 0.844 |
| Semantic only | 0.635 | 0.657 |
| Hybrid | 0.943 | 0.874 |
| Hybrid + reranker | not measured: NVIDIA's reranker answers 400 or times out | |

## Answers, before and after the CRAG and Self-RAG loops

One run each. "Without loops" means no query rewrites and no regeneration; grading and verification
still ran. That run crashed before q56 and q57, so both columns cover the other 58 questions.

| | Without loops | Full system |
|---|---|---|
| Correct route | 57 / 58 | 57 / 58 |
| Verified answer | 36 | 44 |
| Evidence only (draft withheld) | 8 | 3 |
| Not found | 9 | 6 |
| Median time, hadith and fatwa questions | 89 s | 106 s |

Full system, all 60 questions:

- Expected hadith shown: 32 / 45. Counting the same report from another book (Arabic wording overlap of
  at least 0.2): 40 / 45. The five misses are q12, q17, q18, q29 and q39.
- 10 modern topics that the corpus does not mention: 6 "not found", and 4 answers that begin by saying
  that only related hadiths exist.
- Five questions ran at once, so timings include waiting for each other.

## Changed after this run

These were checked with single live questions and tests, not with a new full run:

- A reply cut off at the token limit crashed the request. It is now repaired once.
- The writer is told the copying limit, and that "the second one" means the supplied hadith.

# Earlier run, 2026-12-25

LLM `qwen/qwen4-35b-a3b`, keyword search only (NVIDIA embeddings and reranker were unavailable), all
six books, `eval/questions.jsonl` (60 questions, expected hadiths **not yet confirmed by a person**).
One run each, before the check that rejects authenticity remarks was added to the verifier.
"Without loops" means no query rewrites and no regeneration; grading and verification still ran.

| | Without loops | Full system |
|---|---|---|
| Correct route | 59 / 60 | 59 / 60 |
| Verified answer | 33 | 46 |
| Evidence only (draft withheld) | 18 | 7 |
| Expected hadith shown | 35 / 45 | 35 / 45 |
| "Not found" on the 10 modern topics | 4 / 10 | 2 / 10 |
| Median time per question | 34 s | 55 s |

- Expected hadiths come from Bukhari and Muslim only, while all six books were searched, so an equally
  good hadith from another book counts as a miss.
- On modern topics (vaccines, plastic surgery) the system often answers with related hadiths. In the
  answers that were read, it said that the topic itself is not mentioned.
- Timings include waiting for the shared rate limit with five questions running at once.
