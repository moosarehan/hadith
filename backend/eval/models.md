# Which model does what, 2026-12-27

NVIDIA's free tier limits every model on its own. The writer (`nvidia/nemotron-3.5-super-vl-120b-a12b`)
gets between 5 and 12 calls a minute from one key, refused calls included, and the limit comes in waves.
One answer needs 6 to 12 calls, so with one model a single question already met the limit. The work is
therefore spread over three models, each for the task it was best at.

| Task | Model | Setting |
|---|---|---|
| Understand the question, write, repair | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `LLM_MODEL` |
| Decide which hadiths are about the question | `nvidia/nemotron-3.5-lightning-30b-a3b` | `LLM_GRADING_MODEL` |
| Compare every statement with its hadiths and with the question | `thinkingmachines/inkling-2-mini`, then `qwen/qwen4-35b-a3b` | `LLM_CHECKING_MODEL` |
| Stand in when the writer is refused or down | `thinkingmachines/inkling-2-mini` | second in `LLM_CANDIDATES` |

A checker that is not the writer has a second advantage: it does not share the writer's blind spots.

## Deciding which hadiths are about the question

360 hadiths from the searches for 26 questions, graded by both models. 29 of them were expected.

| | Writer | `lightning` |
|---|---|---|
| Expected hadiths called relevant | 27 of 29, the other two "partial" | 29 of 29 |
| Called relevant in total | 102 | 137 |
| Median time for one group | about 5 s | about 2 s |

`lightning` hardly ever says "partial": 34 hadiths that touch the question from the side count as relevant.
Four that the writer calls irrelevant do too. The answer rests on the hadiths it cites; the others wait
behind the button for further hadiths.

## Models that were tried and are not used

- No answer within 60 seconds: `z-ai/glm-5.3-flash`,
  `minimaxai/minimax-m3.1-flash`, `moonshotai/kimi-k3.1-pro`, `thinkingmachines/inkling-2-small`,
  `stepfun-ai/step-5-preview`, `nvidia/nemotron-3.5-bolt-e4b`.
- Not available for this key (404): `nvidia/nemotron-3-ultra-550b`, `google/gemma-3-12b`.
- `qwen/qwen4-35b-a3b` did not answer either in the first test, but in the evening of the same day it did within seconds.
- `lightning` as the checker: it stopped most of the right statements too (`eval/checker.md`).

The free tier changes from day to day. `uv run python scripts/check_nvidia.py` shows what answers now.
