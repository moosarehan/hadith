# Finding and choosing the hadiths of a topic, 2026-12-28

Occasion: for "what are the rights of a wife?" the clearest hadith (Abu Dawud 2142, Ibn Majah 1850: "What is the
right of the wife of one of us over him?") was not found, and off-topic ones stood above good ones.

## Search

28 everyday questions in English, Urdu and Roman Urdu, all six books. What counts as an answer was collected with
patterns over the whole text, not by a person, so the numbers compare setups and are not a grade for the app. Share
of the different direct hadiths, at most six for each question, that reach the grader:

| Setup | Share |
|---|---|
| Before: 30 hadiths, more search words in English | 0.661 |
| 46 hadiths, and five known hadiths searched by a few of their Arabic words | 0.776 |

The router words its queries differently every time, so the next change was measured on the same router answers,
for 18 of the questions:

| Setup | Share |
|---|---|
| Without the question of a Companion | 0.771 |
| In Arabic only | 0.781 |
| In Arabic, English and Urdu (used) | 0.790 |

For the wife's right, the whole question finds Ibn Majah 1850 or Abu Dawud 2142 among the first four in each
language. The search words "rights of a wife in Islam husband duties" do not find them at all.

Tried and left out:

- The neighbours of a good hit, because books put hadiths of one subject side by side: 0.770 to 0.795 at best.
- Six English queries instead of the known hadiths: the model invents stray ones.
- Ranking by the share of query words that a passage holds: no better than taking turns.

## Choosing

The small grading model called a supplication of the prayer (Nasai 1305) one "before sleep". When the main model
saw only the grader's notes, it repeated the mistake. A larger model now reads the whole hadiths. For six questions the choice
was read through afterwards, by the developer and not by a scholar (rights of a wife, rights of a husband, a guest,
Fajr, and twice what to say before sleep). 30 of the 33 chosen hadiths answer the question. The other three are
about prayer in congregation (Nasai 486), sitting after Fajr (Nasai 1357) and two surahs without a word about sleep
(Nasai 5429). 
That was the main model. The second checking model, `qwen/qwen4-35b-a3b`, chose as well for the same questions: 35 of
36 are on the subject (all but Nasai 486), though it keeps more repeats, four of them by one narrator about the
guest. It also took 1 to 4 seconds, and the main model is then free to write at once, while NVIDIA had refused its
next request in several live answers. So `qwen` did this step at first.

Later on the same day `qwen` was slow or did not answer, and on the website it had chosen "Allah removes the sins of a sick
Muslim" (Abu Dawud 3092) for "What is the reward for visiting the sick?". With the same prompt, which now asks first what
the question is about, the main model left it out and answered in 1.2 to 5 seconds, and in five of five tries it could write
right after that. So the main model chooses, and `qwen` is asked if it takes more than 5 seconds. If it refuses, it still
writes the answer.

## Order, and other sides of a topic

A question about the rights of neighbours brought three hadiths of which two said the same. For 16 everyday topics
the sides that an answer should show were listed (144 in all, again with patterns, not by a scholar). The search had
found nine of ten sides, but only 0.59 of them stood among the 48 that go on to the grader. So the order was
wrong, not the embeddings. NVIDIA's own reranking models no longer answer.

| Setup | All | Topics used for tuning | Untouched topics |
|---|---|---|---|
| Before | 0.59 | 0.59 | 0.59 |
| Local reranker, two models that recall known hadiths, same sayings recognised | 0.67 | 0.68 | 0.65 |

Neighbours went from 7 to 10 of 10 sides. Still weak: supplications before sleep (3 of 10), mercy to children
(4 of 10), backbiting (4 of 9), marriage (6 of 10).

## The same saying twice

Two reports count as one if their Arabic wording overlaps, if two short translations mean the same, or if one holds
the saying of the other: at least 0.6 of its pairs of words (five pairs or more), or ten pairs and 0.35 of them. In
the hadiths of 13 topics every pair above these limits that was read had indeed the same saying in both, for
example Muslim 1976 inside the longer Tirmidhi 491.

Pairs of words miss a saying that is told in another order: Muslim 2563a and 2563d both say "do not envy, do not hate one
another, be brothers", and stood side by side. So two sayings of about one length (at most twice as long) also count as one if
0.45 of what is rare in the shorter one stands in the other. Rare words count more: the sum of ln(hadiths / hadiths with the
word) must be 20 or more. The limits were set on the hadiths of 13 topics and then read on earlier conversations: every pair
above them had the same teaching. Just below them stand pairs that differ, such as two rewards for visiting the sick (17).
It does not find Bukhari 6257 and 6258 (greetings of the Jews and of the People of the Book), which share only 6.

The choosing model was asked for a bare list of repeats. Once the main model put 12 of 16 hadiths about lying
there, and the reader saw two. Now it has to name the hadith that each one repeats, and only then a repeat is left out.
