# The checker: does every sentence say what its hadith says?

The writer retells hadiths in everyday words. Now and then one word is wrong and turns the meaning
around: "writing" (تحریر) for "contempt" (تحقیر), "coughing" for "sneezing", two persons swapped.
`eval/checker.jsonl` holds pairs of the same sentence, once right and once with one such slip.

| Set | Pairs | Where the slips come from |
|---|---|---|
| `first` | 33 | slips that the model really made on the website, and similar ones |
| `held out` | 30 | written before the prompt was tuned, and not looked at while tuning |
| `unseen` | 27 | written last, about other hadiths |

    uv run python scripts/evaluate.py --checker            # all pairs, about 60 calls
    uv run python scripts/evaluate.py --checker unseen     # one set

## Results

Complete runs on `first` and `held out`, 63 pairs, before the check went word by word:

| Checker | Slips found | Right sentences kept |
|---|---|---|
| Writer, first prompt, no reasoning (`first` only) | 14 of 33 | 33 of 33 |
| Writer, short reasoning | 54 of 63 | 58 of 63 |
| Writer, short reasoning, statement put into English first | 59 of 63 | 56 of 63 |
| `thinkingmachines/inkling-2-mini`, short reasoning | 63 of 63 | 59 of 63 |

`nvidia/nemotron-3.5-lightning-30b-a3b` cannot do this. It found 61 of the 63 slips, but it also
stopped 50 of the 63 right sentences.

## Word by word

A model that knows a hadith can read over a wrong word in a sentence about it. So code now lists the words
of an Urdu statement that stand in none of its hadiths. In 50 of 74 Urdu pairs the wrong word is one of
them. For each word on the list the model has to say what the word itself means, what the hadith has in its
place, and whether the two fit. A word that does not fit stops the statement, whatever the final verdict is.

This version still has to be measured on all 90 pairs.
