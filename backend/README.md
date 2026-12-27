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

### Speed

NVIDIA's free tier takes only a few calls a minute for each model, and it counts refused calls too. So three
models share the work (`eval/models.md`): `LLM_MODEL` understands the question and writes, `LLM_GRADING_MODEL`
decides which hadiths are about it, `LLM_CHECKING_MODEL` compares every sentence with its hadiths.

- A refused request (429) stops the calls to that model for 2 to 16 seconds, doubling each time. After 6
  seconds, or 14 for the text itself, the next model takes over. The refused one rests for half a minute, and
  twice as long each time it refuses again, up to eight minutes.
- A request that NVIDIA has not answered after some seconds is sent a second time, and the first answer is used.
- If no model answers, the user sees the hadiths and a notice that the explanation could not be written now.
- `LLM_THINKING=false` is the default. `true` lets every step reason first, which took about three minutes per
  answer. The comparison always reasons, because it overlooks wrong words otherwise (`eval/checker.md`).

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
and marks English translations that the source cuts off inside a word. For a database that was built before
this existed, `uv run python scripts/ingest.py --word-list` adds only these tables.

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
- Routing fallbacks, CRAG states, loop limits, grades and notices are decided by code.
- Answer tokens are streamed only after verification passes. The hadiths themselves are sent as soon
  as they are chosen, before the explanation is written.
- Every sentence is compared with the hadiths it cites. One that says something else is written again
  once, on its own. If it still fails it is left out, with a notice. For questions about a ruling the
  whole draft is withheld. A true sentence that does not help to answer the question is left out too.
- A sentence with a letter of another script is not shown, in any language, unless the word stands in
  the question.
- Roman Urdu has no fixed spelling, so the question is put into one plain sentence once, and every
  later step uses that. The answer is written and checked in Urdu script. Code puts it into Latin letters
  last, from a word list (`app/roman_words.txt`), so no model can slip there.
- The search is narrowed to a chapter only if the question itself speaks of a chapter.
- A hadith whose English translation breaks off in the source is shown as it is, with a notice.
- A draft that repeats 20 words of a hadith in a row, or most of a short one, does not pass.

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
