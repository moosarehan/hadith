# Hadith Lens backend

Answers questions from a local, stored hadith corpus and returns the complete, unmodified
hadiths behind each answer, with references and the scholar's name on every grade. It is a
research assistant, not a mufti.

Adaptive hybrid RAG with CRAG-style correction and Self-RAG-inspired verification, in LangGraph.

## Set up (Windows PowerShell)

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/). Qdrant runs in local file mode, so Docker is not needed.

```powershell
uv sync
Copy-Item .env.example .env
```

In `.env`, set `NVIDIA_API_KEY` (starts with `nvapi-`) and `JWT_SECRET` (32+ characters):

```powershell
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Values in `.env` win over Windows environment variables of the same name.

```powershell
uv run python scripts/ingest.py
uv run python scripts/download_model.py
uv run python scripts/check_nvidia.py
uv run python scripts/build_index.py
uv run python scripts/compare_llms.py
uv run uvicorn app.main:create_app --factory --port 8000
```

- `build_index.py` can be stopped and rerun; finished chunks are skipped. All six books take about
  two hours on a two-core laptop. The local Qdrant file can be open in one program at a time: a
  server that is already running keeps working, one started meanwhile uses keyword search only.
- `compare_llms.py` chooses the LLM and writes `config/model_selection.json`, which is used when
  `LLM_MODEL=auto`. A model id in `LLM_MODEL` overrides it.
- Open http://localhost:8000/docs and use **Authorize** (the username is the email).
- Run exactly one Uvicorn worker. Rate limits and conversation locks live in memory.

### Embeddings

- `EMBEDDING_PROVIDER=local` runs `intfloat/multilingual-e5-small` (MIT, 384 dimensions, 118 MB) on
  the CPU. It needs no key and does not use the NVIDIA rate limit. The file is saved in
  `data/models`, at a pinned revision with a checked SHA-256.
- `EMBEDDING_PROVIDER=nvidia` uses `EMBEDDING_MODEL` through the NVIDIA API, as first designed
  (`nvidia/nemotron-3.5-embed-8b`, `EMBEDDING_DIMENSIONS=1024`). In December 2026 every embedding
  model there answered "DEGRADED" or 404 for this account, hence the local default.
- Each model has its own vector collection, so index again after switching.

### Finding the right hadiths

A broad question ("the rights of neighbours") has many sides, and a search for its words finds one of them again and
again. The steps (`eval/search.md` has the numbers):

1. While the router reads the question, two models name well-known hadiths, each for another side of it (`recall`).
   Their words are only searched for. What is shown always comes from the stored books, so a slip does no harm.
2. The question, its topic and each named hadith are searched by words and by meaning in three languages.
3. The same report from other books or in other words is recognised (`near_duplicate_threshold` for the Arabic,
   `same_meaning_threshold` for the meaning) and takes one place, from the best source.
   So does a saying that stands again inside a longer report, or that is told in another order.
4. A reranker reads the question together with each of the best 60. `RERANKER=local` runs
   `cross-encoder/ms-marco-MiniLM-L6-v2` (Apache 2.0, 23 MB) on the CPU; it gets one English passage of each hadith,
   which takes 2 to 4 seconds. `nvidia` uses `RERANKER_MODEL` there, which answered "DEGRADED" in December 2026.
5. A small model grades 48 of them, and a better one reads the 16 best side by side and chooses up to six.

A hint in code goes with hadiths that are easily told the wrong way round: a gesture with two fingers, and "had it not
been for ..." (`app/graph/evidence.py`). They also bring along how other books translate the same saying, as one translator can
be loose. A word that no Urdu reader knows is replaced by a plain one.

### Speed

NVIDIA's free tier takes only a few calls a minute for each model, and it counts refused calls too. So several
models share the work (`eval/models.md`): `LLM_MODEL` understands the question and writes, `LLM_GRADING_MODEL`
decides which hadiths are about it, `LLM_CHECKING_MODEL` compares every sentence with its hadiths. This one takes
several names in order of trust, and the later ones also help out with everything but the text itself.

- A refused request (429) stops the calls to that model for 2 to 16 seconds, doubling each time. After 6
  seconds, or 14 for the text itself, the next model takes over. A check goes to the next model at once: in 15
  waves of refusals the checking model came back within 6 seconds only once. If all refuse, each gets one more
  turn, `LLM_MODEL` last and longest. The refused one rests for half a
  minute, and twice as long each time it refuses again, up to eight minutes.
- A request that NVIDIA has not answered after 5 to 12 seconds, depending on the task, is sent a second time, and
  the first answer is used. If neither arrives within 10 seconds, the next model is asked as well, except for the
  text itself.
- A reranker that failed is tried again in the background, so no question waits for it.
- While somebody uses the app, the search data is read once a minute (`app/db/warm.py`). Otherwise Windows moves it
  to the page file, and the first search after a pause took more than a minute on a laptop with a hard disk. It
  starts when the list of conversations is opened and stops 15 minutes after the last sign of a user.
- If no model answers, the user sees the hadiths and a notice that the explanation could not be written now.
- `LLM_THINKING=false` is the default. `true` lets every step reason first, which took about three minutes per
  answer. The comparison always reasons, because it overlooks wrong words otherwise (`eval/checker.md`).

### Follow-ups

Every answer is saved with the ids of its hadiths, so a conversation knows what stands on the screen.
`app/graph/memory.py` counts there in code, without a model:

- "chauthi hadith samjhao", "explain the 2nd one", "1 hadees 1 question ko easy explain krdo" mean exactly that
  hadith, in the order in which the website shows them: first as the answer cites them, then the rest, then those
  behind "show more". Explaining one hadith does not change the list.
- "hadees 1 2 aur 3 teeno smjhadu" means these three. Roman Urdu is written in many ways, so code also compares
  words by their consonants, and what it still does not know the model decides.
- "is ko English mein karo", "Roman Urdu mein", "اردو میں" repeat the last explanation in that language. Without
  such a wish, an answer is in the language of the message.
- Asked once more in the same language, the explanation becomes simpler.
- A number that was not shown gets a fixed sentence that says how many there were.

A message that asks something else, such as "what is the reward in the second hadith?", also goes to the model,
which gets the same numbered list. The hadith and its translations always come from the database, letter for
letter. Only the explanation is written by a model, and it is checked like every answer.

### From a question to its hadiths

1. `LLM_MODEL` puts the question into search words, into a whole sentence as a Companion would have asked it (in
   Arabic, English and Urdu), and names five known hadiths with a few of their Arabic words. All of that only
   searches: "What is the right of the wife over her husband?" finds what "rights wife husband duties" does not,
   and the Arabic words of a hadith are the same in every book while its translations differ.
2. Hadiths that only say "the tradition above was also transmitted through another chain" are never found for a
   topic (`app/corpus/pointers.py`). Asked for by number, they are shown with a notice and explained together with
   the hadith they point at.
3. `LLM_GRADING_MODEL` grades up to 48 hadiths in four requests: direct, relevant, partial, irrelevant.
4. `LLM_MODEL` (if it is slow or refuses, the last `LLM_CHECKING_MODEL`) reads the direct ones side by side and chooses up to six: the most direct first,
   no report twice, nothing about another situation. The merely relevant ones are used only if fewer than three
   are direct. If this step fails or takes over 12 seconds, the grades decide. Behind "show more"
   stand the other direct ones. A hadith that turned out to be about something else is not shown at all.
5. The writer reads the chosen ones once more. A hadith that none of its sentences needed goes behind "show more"
   as well, so what stands beside the answer is what the answer is about. So does one whose sentence turned out to be
   about something else.

### Vector storage

- `QDRANT_PATH=data/qdrant` keeps the vectors in a local file. The server loads them into memory at
  startup, so **restart it after `build_index.py`**. With all six books on a laptop with a hard
  disk, starting takes about a minute and briefly needs 2.3 GB of memory, then about 1 GB.
- To use a Qdrant server instead, set `QDRANT_PATH=` (empty) and run `docker compose up -d`. The two
  stores are separate, so index again after switching.

Without vectors or embeddings the app still runs on keyword search and says so in a notice.
`GET /api/v1/health/ready` lists what is missing.

### Words

`ingest.py` also counts every Urdu word of the hadiths, finds its English meaning from the parallel texts,
marks English translations that the source cuts off inside a word, and marks the hadiths that only point at
another one. For a database that was built before this existed, `uv run python scripts/ingest.py --word-list`
adds only these tables.

## Test and evaluate

```powershell
uv run pytest -n 3
uv run python scripts/evaluate.py
uv run python scripts/evaluate.py --answers
uv run python scripts/evaluate.py --answers --baseline
uv run python scripts/evaluate.py --checker
uv run python scripts/evaluate.py --checker unseen
uv run python scripts/sample_for_review.py
uv run pip-audit
```

Tests need no network or keys. `eval/questions.jsonl` marks every row `"confirmed": false` until a
person has checked the expected hadiths. They were chosen from Bukhari and Muslim only.
With a server running, `scripts/smoke_server.py` exercises it over HTTP.

## Guarantees enforced in code

- The LLM returns ids only. `HadithStore.get_many` is the one path for hadith text, and it checks
  the stored SHA-256 on every read.
- A hadith is kept whole or dropped whole (`refine_evidence` returns ids only).
- Of the hadiths that answer equally directly, sahih and hasan ones come before weak and disputed ones. A side
  of the topic for which only weaker reports were found still gets its turn, and every card shows its grade.
- Routing fallbacks, CRAG states, loop limits, grades and notices are decided by code.
- Answer tokens are streamed only after verification passes. The hadiths themselves are sent as soon
  as they are chosen, before the explanation is written.
- Every sentence is compared with the hadiths it cites. One that says something else is written again
  once, on its own. If it still fails it is left out, with a notice. For questions about a ruling the
  whole draft is withheld. A true sentence that does not help to answer the question is left out too.
- A sentence with a letter of another script is not shown, in any language, unless the word stands in
  the question. If only one to three words slipped in, code puts Hindi letters into Urdu ones, a second model
  gives the right word for the rest, and the sentence is then checked like every other.
- An explanation has at most six parts, so checking it takes few requests. For a hadith of more than 250 words the
  model first numbers all its scenes, then puts all of them into at most eight chapters and tells each chapter in a few
  short sentences (`explain_long`). So nobody is left out, neither the second of three men nor the end. Code puts the
  steps into the order of the hadith, has a forgotten chapter told by itself, and divides long paragraphs. The model
  always gets the whole hadith: no part of a text is ever cut off, neither on the screen nor in a request.
- An explanation has to be easier than the translation. The model writes it as if for a child and names the hard
  words in it, and code puts their meaning behind the sentence in which they first come. An Urdu word that more than
  100 passages contain counts as known. The checker accepts such a meaning although no hadith states it.
- "Like these two" with two fingers held together comes in fourteen hadiths. `for_prompt` tells the models what is meant.
- Of the same report in several books, the search adds the one from Bukhari or Muslim, or at least a sound one,
  right behind the weaker one, and that one is chosen first. On 28 questions this found 165 instead of 149 of the
  wanted hadiths. Other Arabic names of the topic as extra searches were tried too: they found fewer.
- If a question is about the end or the punishment of somebody, the router asks what becomes of him on the Day of
  Resurrection, and this search gets two turns. The hadiths say it like that, and "What is the end of one who breaks
  his promise?" did not find them. Two turns for every question found fewer hadiths (141 instead of 147).
- A hadith that the user names by number is opened at once. If the model that reads the question takes longer
  than six seconds, the hadith is simply explained.
- Roman Urdu has no fixed spelling, so the question is put into one plain sentence once, and every
  later step uses that. The answer is written and checked in Urdu script. Code puts it into Latin letters
  last, from a word list (`app/roman_words.txt`), so no model can slip there.
- The search is narrowed to a chapter only if the question itself speaks of a chapter.
- A hadith whose English translation breaks off in the source is shown as it is, with a notice.
- A draft that repeats 20 words of a hadith in a row, or most of a short one, does not pass.
- A sentence that is rejected again after its repair gets one last hearing: `LLM_MODEL` sees the sentence, the hadith
  and the objection, and only if the objection is false the sentence stays (`eval/checker.md`).
- "Why", "who" or "how many" about a shown hadith is a question, also with "explain it in easy words" behind it. If the
  hadith gives no reason, the answer says so. A deed for which something is promised or threatened counts as the reason.
- A note about several hadiths is checked against each of them separately, so none is said to tell what only another one tells.
- An explanation that only repeats the translation is written once more.

## Security notes

- Tokens travel only in the `Authorization` header or a JSON body. The app never sets or reads a
  cookie. **If cookies are ever added, `SameSite`, `Secure`, `HttpOnly` and a CSRF token are
  mandatory first.**
- Rate limits use the direct client address. Behind a reverse proxy, configure Uvicorn's
  `--proxy-headers` and `--forwarded-allow-ips` for that proxy only.
- Production needs HTTPS, `APP_ENV=production` and exact `ALLOWED_HOSTS` and `CORS_ORIGINS`.

### For the frontend

- Render every string as text. Never use `dangerouslySetInnerHTML`; sanitize if Markdown is ever
  rendered.
- Keep the access token in memory, not `localStorage`, and set a strict CSP.
- The streaming endpoint is a POST with an auth header: use `fetch`, not `EventSource`.
- Always show the full hadith; collapsing a long one is a display choice.

## Before a public launch

- **The free NVIDIA API is for prototyping and testing, not production.** Use a paid or
  self-hosted deployment.
- Questions are sent to NVIDIA. Tell test users not to enter personal information.
- Registration does not verify email addresses. Add verification.
- Check the rights of every translation (`data/ATTRIBUTION.md`).
- Check the sample CSV against a printed or official edition; the dataset is a community one.
