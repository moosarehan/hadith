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

Measured on all 90 pairs, one statement of each pair right and one wrong:

| Checker | Set | Slips found | Right sentences kept |
|---|---|---|---|
| `qwen/qwen4-35b-a3b`, no reasoning | `first` | 31 of 33 | 30 of 33 |
| | `held out` | 29 of 30 | 30 of 30 |
| | `unseen` | 26 of 27 | 27 of 27 |
| | all | 86 of 90 | 87 of 90 |

`inkling-2-mini` and the writer still have to be measured in this version. On 2026-12-27 `inkling-2-mini` refused
nearly every call, and `qwen` answered 68 calls in three runs without one refusal, in about 8 seconds each. Two
runs at the same time were refused. So the order is `inkling-2-mini`, `qwen`, writer: the most careful one is
asked first, and nobody waits for it when it refuses.

## Relations turned round

An answer said that a man "has a right to the honour of his daughter", but the hadith says that he is honoured
because of her. Every single word was right, so the list of words could not show it. The checker is now asked to
say who does what to whom, whose something is and because of whom, and to stop an answer to one person's special
case that is told of everybody. `relations` has six such pairs, two of them from real answers.

| Checker | Set | Slips found | Right sentences kept |
|---|---|---|---|
| `qwen/qwen4-35b-a3b`, no reasoning | `relations` | 5 of 6 | 6 of 6 |
| | `first` | 32 of 33 | 30 of 33 |
| | `held out` | 28 of 30 | 30 of 30 |
| | `unseen` | 25 of 27 | 27 of 27 |
| | all | 90 of 96 | 93 of 96 |

The three older sets together stay as they were: 85 instead of 86 of 90 slips, and 87 right sentences kept.

## Loose translations and "if not"

Bukhari 6981 says "had I not heard this, I would not have sold it to you", and an answer told that he did not sell.
The English there also speaks of a neighbour's "right to be taken care of", where other hadiths have "more right to property
that is near". The writer and the checker now get a hint for "if not" (لولا), and up to two translations of
the same saying from other hadiths. The checker first writes down the Arabic words that decide. `arabic` has seven
such pairs, one from a real answer. These were used while the change was made, so they are no held-out test.

| Setup | Set | Slips found | Right sentences kept |
|---|---|---|---|
| With the Arabic words and the hint | `arabic` | 6 of 7 | 5 of 7 |
| Also with the other translations | `arabic` | 6 of 7 | 7 of 7 |
| With the Arabic words and the hint, 11 of 12 pairs answered | `relations` | 5 of 5 | 6 of 6 |

The slip that is still missed is the loose translation itself, when a statement repeats it word for word.
The three older sets were not measured again with this version.

## A false objection

The checker also rejects about one right sentence in twenty. "What is backbiting?" was once answered without its definition:
the repaired sentence was right, and one model rejected it. A vote of three models was tried first, but NVIDIA refused two of
them nearly all the time. Now one model sees the sentence, the hadith and the objection, and says whether the objection is true
(`judge_objections`). It is asked only when nothing can be written again. Measured with `LLM_MODEL`:

| Objections | Right sentences saved | Wrong sentences kept out |
|---|---|---|
| made by the checking models in earlier runs, and two about backbiting | 4 of 5 | 10 of 10 |
| made from the `unseen` pairs 5 to 12 | 8 of 8 | 8 of 8 |

## About something else

"Allah removes the sins of a sick Muslim" had passed as an answer to "What is the reward for visiting the sick?". The
checker now writes down what is asked and what the sentence is about before it says whether it helps. The main model then found
4 of 5 sentences beside the question and dropped none of 11 that help (7 questions). `qwen` still lets it pass, so the choice
of the hadiths has to be right in the first place.

## One note for two hadiths

"Disobeying parents, shirk and false testimony are great sins" stood beside Bukhari 6870 and 6919, but 6870 speaks of a false
oath. The checker saw both at once and found the words in one of them. Now code lays such a note beside each hadith
separately. The hadiths that say it keep the note, and for the others one is written from their own text. If that fails, they stand
without a note.

Nine notes of earlier answers were checked again in this way: 4 had a hadith that did not say it, each time for a reason
that holds in the Arabic, and the other 5 passed.

A right sentence about "the woman who imitates men" (کرنے والی) was stopped because the checker took والی, which only joins the
words, for a guardian. Code itself had handed it over as a new word. Such words are left out now.

## Only told again

"Explain it in easy words" sometimes brought the translation once more. Code now measures how many words of an explanation
are not in the translation. Of 45 earlier explanations in Urdu, those below 0.13 had only told the hadith again. Then the
writer gets one more turn.

The meaning itself was the harder part. "They are your Paradise and your Hell" was only repeated, and when the writer did say
that good treatment of the parents can lead to Paradise, the checker stopped it: "the hadith does not say this". Now the writer
fills in each figure of speech, what it stands for and one easy sentence about it, code puts this sentence into the
explanation, and the checker sees what the picture stands for. Two right meanings of this hadith then passed, and an
invented one and one with Paradise and Hell swapped were stopped. These are only four sentences about one hadith.

In Hindi and Arabic, for which the reader sees no translation or the original, only the number of statements counts.

## Why?

"Why is envy allowed for two men?" was answered with the hadith itself, as if "it is allowed for two men" were the reason,
and once with a reason of the model's own ("the mother has a greater right"). Now code looks for a word that joins a reason
(because, for he, so that, "not he who ..., but he who ...", and their Arabic). If there is none, code itself says that the hadith
does not state the reason, and the model only tells what it does say. In the last run over 9 questions about 9 hadiths (5 without
such a word) no reason was made up. A deed for which something is
promised counts as its reason ("whoever visits a sick man, the angels pray for him"). A reason that is only implied in another way is
still reported as "not stated in so many words".

Twice an answer denied a reason that is there: "he will not enter Paradise whose neighbour is not safe from him" was not
seen as a condition, and the writer overlooked "the one who disobeys his parents". Code now also looks for the Arabic مَن
(whoever), hands the writer the places it has found, and asks once more if the writer still sees no reason. In every eighth
hadith of the database it finds a place in 45% instead of 41%. The envy of two men still has none.

## Words that nobody knows

The writer once put the Arabic word متحاب into an Urdu sentence. A word that is in no Urdu hadith translation and not
in the list of Urdu words is now replaced by a plain one. In 307 sentences of earlier answers this finds 14 words,
nearly all slips (پتنی, دینر).
