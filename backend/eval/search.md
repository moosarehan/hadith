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
next request in several live answers. So `qwen` does this step.
