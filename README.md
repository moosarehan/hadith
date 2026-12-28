# Hadith Lens

**Ask a question in English, Urdu or Roman Urdu. Read the complete hadiths behind the answer.**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-1C3C3C)
![Next.js 16](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white)
![three.js](https://img.shields.io/badge/three.js-3D-000000?logo=threedotjs&logoColor=white)

Hadith Lens is a full-stack research assistant for the six major hadith collections. It searches 34,352 stored
records by words and by meaning, chooses the ones that answer the question, and shows each of them whole, in Arabic
with its translation, its citation and the name of every scholar who graded it. A language model writes the short
notes in the margin. Every note is compared with its hadith before anybody sees it.

> **It is a research assistant, not a mufti.** It gives no religious rulings. The notes are written by a language
> model and can be wrong, so read the hadith itself, and ask a qualified scholar about your own situation.

![The opened book with the question field](frontend/design/screens/02-home.jpg)

## Contents

- [Why it exists](#why-it-exists)
- [What it can do](#what-it-can-do)
- [Screens](#screens)
- [How it works](#how-it-works)
- [Technology](#technology)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API](#api)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Evaluation](#evaluation)
- [Security and privacy](#security-and-privacy)
- [Known limits](#known-limits)
- [Before a public launch](#before-a-public-launch)
- [Troubleshooting](#troubleshooting)
- [Data and licences](#data-and-licences)

## Why it exists

A chatbot that is asked for a hadith can invent one, attach a real one to the wrong book, or quote half of it. With
this subject, that is not a small mistake. Hadith Lens is built so that the model never supplies the hadith:

| Risk | What the code does about it |
|---|---|
| An invented hadith | The model returns ids only. The text comes from the local database, through one single function. |
| A changed text | A SHA-256 checksum is compared on every read. Hadith text is shown letter for letter as stored. |
| Half a hadith | A hadith is shown whole or not at all, and the language models always get the whole text too. |
| A note that says something else | Each sentence is compared with every hadith it cites. A wrong one is written again, then left out. |
| A hidden weak grading | Every hadith carries its authenticity and the names of the scholars who graded it. |
| An answer where there is none | If nothing fits, the app says so. |

## What it can do

**Questions**

- Ask in English, Urdu, Roman Urdu, Hindi or Arabic. The answer comes in the language of the question. The interface
  itself is in English and Urdu.
- Ask about a topic ("What is the reward for visiting the sick?") or open a hadith by its number ("Bukhari 6116").
- Roman Urdu has no fixed spelling. The app understands many ways of writing a word, and spells its own answers from
  a word list of more than 5,000 entries.

**Follow-ups**

- "Explain the 2nd one", "chauthi hadith samjhao" and "hadees 1 2 aur 3 teeno smjhadu" mean exactly those hadiths, in
  the order on the screen. Code counts them, not a model.
- "Why?", "who?" and "how many?" about a shown hadith get an answer from that hadith. If it gives no reason, the
  answer says so.
- "Explain it in easy words" tells what is meant, with hard words and figures of speech explained. Asked again, it
  becomes simpler.
- "Is ko English mein karo" says the last explanation again in another language.

**Reading**

- The Arabic text with an English or Urdu translation, the chapter, the citation and all gradings.
- The hadiths appear as soon as they are chosen, before the notes are finished.
- Further hadiths on the topic stand behind "Show more".
- Conversations are saved for each account and can be opened, renamed and deleted.
- Six collections to browse, a day and a night theme, right-to-left layout for Urdu, and a setting for less motion.

## Screens

These pictures show the [design prototype](frontend/design/DESIGN.md) that the website was built from. Two things in
them are not on the website, because the backend does not send them: the red line over single words of a hadith, and
the list of crossed-out hadiths while it is checking.

| An answer | The same in Urdu |
|---|---|
| ![A hadith with a note in the margin](frontend/design/screens/04-answer.jpg) | ![The Urdu home page and an Urdu answer](frontend/design/screens/05-urdu.jpg) |

| The six collections | Night theme |
|---|---|
| ![Six marbled volumes on a desk](frontend/design/screens/08-collections.jpg) | ![The home page and the collections at night](frontend/design/screens/06-night.jpg) |

**On a phone**

![Five screens on a phone](frontend/design/screens/07-phone.jpg)

The book, the leather and the marbled paper are drawn by code. The paper of a question is made from its words, so the
same question always has the same paper.

## How it works

### The parts

```mermaid
flowchart LR
    B["Browser"] -->|"HttpOnly cookies"| N["Next.js server<br/>port 5173"]
    N -->|"Bearer token"| F["FastAPI<br/>port 8000"]
    F --> G["LangGraph<br/>question to answer"]
    G --> H[("SQLite<br/>hadiths and FTS5")]
    G --> Q[("Qdrant<br/>vectors")]
    G --> O["Embedding model and<br/>reranker, on the CPU"]
    G --> L["NVIDIA API<br/>language models"]
    F --> A[("SQLite<br/>accounts and conversations")]
```

The browser never holds a token. It talks to the Next.js server, and only that server talks to the backend. The
hadiths, the search and the two small models run on your own computer. Only the language models are called over the
network.

### From a question to an answer

```mermaid
flowchart TD
    S(["Question"]) --> C["Read the question<br/>and what came before it"]
    C -->|"unclear"| Z
    C --> R{"What kind of<br/>question?"}
    R -->|"a named hadith"| K["Open it from the database"]
    R -->|"general"| T["Short general reply"]
    R -->|"a topic"| E["Search by words and by meaning"]
    T -->|"needs hadiths"| E
    K -->|"explain it"| W
    K -->|"only show it"| Z
    E --> D["Grade every hadith found"]
    D -->|"enough"| P["Choose up to six"]
    D -->|"not enough"| Y["Search in other words<br/>at most twice"]
    Y --> E
    D -->|"nothing fits"| X["Say that nothing was found"]
    P --> W["Write a note for each hadith"]
    W --> V{"Does every note say<br/>what its hadith says?"}
    V -->|"yes"| Z(["Answer"])
    V -->|"no, write it again"| W
    V -->|"still no"| U["Show the hadiths<br/>without notes"]
    U --> Z
    X --> Z
```

This is adaptive hybrid RAG with a correction loop in the manner of CRAG and a check of the finished text in the
manner of Self-RAG. The models grade and write. Which way to go, how often to repeat and what may be shown is decided
by code (`backend/app/graph/graph.py`).

1. **Understand.** The router tells a topic from a named hadith and puts the question into search words and into whole
   sentences in Arabic, English and Urdu.
2. **Recall.** Meanwhile two models name well-known hadiths about different sides of the topic. Their words are only
   searched for and never shown, so a slip there does no harm.
3. **Search.** SQLite FTS5 finds words, Qdrant finds meaning, in three languages. Reciprocal rank fusion joins the
   lists.
4. **Join repeats.** The same report from several books takes one place, from the best source.
5. **Rerank.** A small cross-encoder reads the question together with each of the best 60.
6. **Grade and choose.** One model grades up to 48 hadiths, a larger one reads the best side by side and chooses up to
   six. Among equally direct ones, sound reports come before weak ones.
7. **Write.** The model writes a short note for each hadith, or an explanation if one was asked for.
8. **Check.** Code looks for foreign letters, copied text and unknown words. Then a model compares every note with each
   hadith it cites: who, what, how many, under which condition, and because of whom.
9. **Repair or leave out.** Only the notes that failed are written again. One that fails again gets a last hearing, and
   is left out if the objection holds.

The details, and the reason for each of them, are in the [backend README](backend/README.md).

## Technology

| Part | Used |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic 2 |
| Orchestration | LangGraph 1.x with an SQLite checkpointer, LangChain |
| Language models | NVIDIA's OpenAI-compatible API. By default Nemotron 3.5 Super writes, Nemotron 3.5 Lightning grades, Inkling 2 Mini and Qwen 4 check |
| Embeddings | `intfloat/multilingual-e5-small` (ONNX, on the CPU) |
| Reranker | `cross-encoder/ms-marco-MiniLM-L6-v2` (ONNX, on the CPU) |
| Search | SQLite FTS5, Qdrant in local file mode or as a server |
| Accounts | JWT access tokens, rotating refresh tokens, Argon2 password hashes |
| Frontend | Next.js 16, React 19, TypeScript, plain CSS, next-intl, TanStack Query, Zustand, Zod |
| 3D | three.js |
| Tests | pytest, Vitest, Testing Library, Playwright, axe |

## Getting started

The commands are for Windows PowerShell. On macOS and Linux use `cp` instead of `Copy-Item`. The project has been
developed and run on Windows 10.

### You need

- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 22.18 or newer and [pnpm](https://pnpm.io/installation)
- An API key from [NVIDIA](https://build.nvidia.com), it starts with `nvapi-`
- About 1.5 GB of free disk space for the data and the models, besides the packages, and 4 GB of free memory while the backend starts

Docker is not needed.

### 1. Get the code

```powershell
git clone https://github.com/moosarehan/hadith.git
cd hadith
```

### 2. Set up the backend

```powershell
cd backend
uv sync
Copy-Item .env.example .env
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Open `.env`, put your NVIDIA key behind `NVIDIA_API_KEY=` and the printed text behind `JWT_SECRET=`. Never commit this
file. Git ignores it already.

### 3. Load the hadiths and build the search

```powershell
uv run python scripts/ingest.py
uv run python scripts/download_model.py
uv run python scripts/check_nvidia.py
uv run python scripts/build_index.py
```

| Script | What it does |
|---|---|
| `ingest.py` | Downloads the pinned dataset, checks it and builds `data/hadith.sqlite` |
| `download_model.py` | Downloads the embedding model and the reranker, at a pinned version |
| `check_nvidia.py` | Shows which models answer with your key |
| `build_index.py` | Computes the vectors. **This takes about two hours** on a two-core laptop. It can be stopped and started again, and goes on where it was |

### 4. Start the backend

```powershell
uv run uvicorn app.main:create_app --factory --port 8000
```

It needs a minute or more to start, because it loads all vectors into memory. The API documentation is then at
http://localhost:8000/docs.

### 5. Start the website

In a second window, from the root of the repository:

```powershell
cd frontend
pnpm install
Copy-Item .env.example .env.local
pnpm build
pnpm start
```

Open http://localhost:5173, create an account and ask a question. Use exactly this address: requests from any other
one, `127.0.0.1` included, are refused. For development, `pnpm dev` replaces the last two commands.

## Configuration

### Backend, `backend/.env`

| Name | In `.env.example` | Meaning |
|---|---|---|
| `NVIDIA_API_KEY` | empty | Your key. Required |
| `JWT_SECRET` | empty | Signs the access tokens, 32 characters or more. Required |
| `LLM_MODEL` | `nvidia/nemotron-3.5-super-vl-120b-a12b` | Understands the question and writes |
| `LLM_GRADING_MODEL` | `nvidia/nemotron-3.5-lightning-30b-a3b` | Decides which hadiths are about the question |
| `LLM_CHECKING_MODEL` | two models | Compares every note with its hadiths. Several names, the most trusted first |
| `LLM_THINKING` | `false` | `true` lets every step reason first, which is much slower |
| `EMBEDDING_PROVIDER` | `local` | `local` or `nvidia`. Index again after a change |
| `RERANKER` | `local` | `local` or `nvidia` |
| `QDRANT_PATH` | `data/qdrant` | Vectors in a local file. Empty: use the server at `QDRANT_URL` |
| `ENABLED_COLLECTIONS` | all six | Which books are used |
| `NVIDIA_REQUESTS_PER_MINUTE` | `35` | Own limit for calls to the API |
| `MAX_EVIDENCE` | `6` | Most hadiths that an answer rests on |
| `MAX_REWRITES`, `MAX_REGENERATIONS` | `2`, `1` | How often to search and to write again |
| `CORS_ORIGINS`, `ALLOWED_HOSTS` | localhost | Set exact values in production |
| `APP_ENV` | `development` | `production` turns the API documentation off |

### Frontend, `frontend/.env.local`

| Name | In `.env.example` | Meaning |
|---|---|---|
| `API_BASE_URL` | `http://localhost:8000/api/v1` | Address of the backend. Only the Next.js server uses it |
| `APP_ORIGIN` | `http://localhost:5173` | The exact address that people open |

## API

Everything is under `/api/v1`. All routes except registering, signing in, refreshing and health need
`Authorization: Bearer <access token>`.

| Method | Path | What it does |
|---|---|---|
| `POST` | `/auth/register`, `/auth/login` | Create an account, sign in |
| `POST` | `/auth/refresh`, `/auth/logout` | Exchange a refresh token, end the session |
| `GET` | `/auth/me` | The signed-in user |
| `GET`, `POST` | `/conversations` | List conversations, start one |
| `GET`, `PATCH`, `DELETE` | `/conversations/{id}` | Read, rename or delete one |
| `POST` | `/conversations/{id}/messages` | Ask, and get the finished answer |
| `POST` | `/conversations/{id}/messages/stream` | Ask, and get the answer as server-sent events |
| `GET` | `/collections` | The collections and their sizes |
| `GET` | `/hadiths/{collection}/{citation}` | One hadith by its number, for example `/hadiths/bukhari/6116` |
| `GET` | `/health/live`, `/health/ready` | Is it running, and what is missing |

A question is sent as `{"message": "What is the reward for visiting the sick?"}`. The stream sends these events:

| Event | Content |
|---|---|
| `status` | The stage that the backend is really in |
| `hadiths` | The complete hadiths, already before the notes are written |
| `notices` | Fixed sentences, for example that only weak reports were found |
| `token` | The words of the notes, sent only after the check has passed |
| `done` | The whole answer |
| `error` | A code and a message |

The stream is a `POST` with a header, so read it with `fetch`, not with `EventSource`.

## Project structure

```
hadith/
├── backend/
│   ├── app/
│   │   ├── api/          Routes, request and response models, middleware
│   │   ├── auth/         Passwords, tokens, rate limits
│   │   ├── corpus/       Download, checks, citations, gradings, chunks
│   │   ├── db/           The hadith store and the database of accounts
│   │   ├── graph/        The LangGraph workflow, one file for each node
│   │   ├── llm/          Calls to the models, their schemas and prompts
│   │   └── retrieval/    Keyword and vector search, fusion, reranker
│   ├── eval/             Questions, test pairs and written results
│   ├── scripts/          Set up, index, evaluate
│   └── tests/
└── frontend/
    ├── design/           The design: rules, prototype, pictures
    ├── messages/         Every sentence of the interface, English and Urdu
    ├── src/
    │   ├── app/          Pages, and the server layer in app/api
    │   ├── components/   The book, answers, chat, collections, sign-in
    │   ├── lib/          API client, session, event stream, language
    │   └── scene/        The 3D book and the marbled paper
    └── tests/            Unit, browser and comparison tests
```

## Testing

```powershell
cd backend
uv run pytest -n 3
```

```powershell
cd frontend
pnpm typecheck
pnpm lint
pnpm test
pnpm build
pnpm test:e2e
```

The backend has 569 tests. They need neither a network nor a key. The browser tests start the production build and a
stand-in backend by themselves, and cover desktop and phone, English and Urdu, and both themes. `pnpm test:real` asks
real questions of a running backend and uses the quota of your key.

## Evaluation

Tests show that the code does what it should. Whether the answers are good is measured separately. The files in
[`backend/eval`](backend/eval) hold the questions, the results and what was tried and left out. Some of them, as measured
from 26 to 28 December 2026:

| What | Result |
|---|---|
| Keyword search alone, Recall@10 on 33 questions | 0.939 |
| Hybrid search, Recall@10 on the same questions | 0.943 |
| Correct route, 60 questions | 60 of 60 |
| Verified answers, 60 questions | 53, two not found, none with the notes withheld |
| Wrong notes found by a checking model (Qwen 4), 96 pairs | 90 of 96 |
| Right notes kept by the same model | 93 of 96 |

Please read these numbers with care:

- The expected hadiths were chosen by the developer and are **not yet confirmed by a scholar**.
- In the same run of 60 questions, one of the expected hadiths was shown for 30 of 45.
- Each result is a single run, and some pairs were used while the checker was being improved.
- When NVIDIA's free tier refuses the checking models, the writing model checks its own notes. It overlooks more.

```powershell
cd backend
uv run python scripts/evaluate.py
uv run python scripts/evaluate.py --answers
uv run python scripts/evaluate.py --checker unseen
```

## Security and privacy

- Tokens live only in `HttpOnly`, `SameSite=Lax` cookies of the website. No script in the page can read them.
- Passwords are hashed with Argon2. A refresh token works once, and using it a second time ends the session.
- Signing in and asking questions are rate-limited.
- Every page has a Content-Security-Policy with a new nonce, and text from the backend is shown as plain text.
- Passwords, tokens and questions are never written to a log.
- **Questions are sent to NVIDIA**, since the language models run there. Do not enter personal information.
- Accounts and conversations stay in local SQLite files that Git ignores.

## Known limits

- **The notes can still be wrong.** The checks find most slips, not all. That is why the full hadith stands beside every note.
- **Speed.** An answer usually takes 15 to 45 seconds, and more than a minute when the free tier refuses calls.
- **The dataset is a community one** and not an official edition. Some translations are loose or break off in the source.
- 262 records of Sahih Muslim have no citation number in the dataset, so they have no page of their own.
- The backend and the website each run as one single process. Rate limits and locks live in memory.
- The reranker reads English only, and gets one passage of the English translation of each hadith.
- Email addresses are not verified.

## Before a public launch

- Use a paid or self-hosted deployment of the models. The free NVIDIA API is meant for prototypes and tests.
- Check the rights of every translation, see [ATTRIBUTION.md](backend/data/ATTRIBUTION.md).
- Have a scholar review a sample of answers, and compare the texts with an official edition.
- Serve everything over HTTPS, with `APP_ENV=production` and exact `ALLOWED_HOSTS` and `CORS_ORIGINS`.
- Add email verification.
- Move rate limits and sessions to a shared store if you need more than one process.

## Troubleshooting

| What you see | What to do |
|---|---|
| The website cannot reach the backend | The backend needs a minute or more to start. Open http://localhost:8000/api/v1/health/ready, it lists what is missing |
| Requests are refused | Open `http://localhost:5173`, not `127.0.0.1` |
| A notice about keyword search only | The vectors are missing or in use by another program. Run `build_index.py`, then restart the backend |
| New vectors are not found | Restart the backend after `build_index.py`, it reads them only when it starts |
| Hadiths without notes, or long waits | NVIDIA is refusing calls (status 429). Wait a minute, or see with `check_nvidia.py` which models answer |
| A setting seems to be ignored | Check the spelling in `.env`. Its values win over Windows variables of the same name |

## Data and licences

| Collection | Records |
|---|---|
| Sahih al-Bukhari | 7,583 |
| Sahih Muslim | 7,481 |
| Sunan an-Nasai | 5,683 |
| Sunan Abi Dawud | 5,274 |
| Sunan Ibn Majah | 4,342 |
| Jami at-Tirmidhi | 3,989 |
| **Total** | **34,352** |

- The texts come from [fawazahmed0/hadith-api](https://github.com/fawazahmed0/hadith-api) at a pinned commit. They are
  not in this repository, `ingest.py` downloads them. The licence of that repository does not settle the rights of
  the individual translators, see [ATTRIBUTION.md](backend/data/ATTRIBUTION.md).
- Fonts and other third-party work are listed in [THIRD_PARTY.md](frontend/THIRD_PARTY.md).
- This repository has no licence yet, so all rights stay with the author.

## Further reading

- [Backend README](backend/README.md): retrieval, checks, speed and security in detail
- [Frontend README](frontend/README.md): the website, its tests and its speed
- [Design](frontend/design/DESIGN.md): the rules of the book, the paper and the motion
- [Search results](backend/eval/search.md) and [checker results](backend/eval/checker.md): what was measured

## Author

[moosarehan](https://github.com/moosarehan)
