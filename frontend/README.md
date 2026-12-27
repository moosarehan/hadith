# Hadith Lens frontend

The website for the [Hadith Lens backend](../backend/README.md). People ask a question and read
the complete hadiths behind the answer, each with its citation, its authenticity and the names of
the scholars who graded it. It is a research assistant, not a mufti.

Next.js 16, React 19, TypeScript, three.js, plain CSS. English and Urdu.

The design is in [design](design/DESIGN.md): a marbled hadith book that opens on a desk. Where the site
and the prototype differ, the prototype is right.

## Start it (Windows PowerShell)

Needs Node 22.18 or newer and [pnpm](https://pnpm.io/installation). Start the backend first, in its
own window. It needs about a minute:

```powershell
cd backend
uv run uvicorn app.main:create_app --factory --port 8000
```

Then the website, in a second window:

```powershell
cd frontend
pnpm install
Copy-Item .env.example .env.local
pnpm build
pnpm start
```

Open http://localhost:5173. Use exactly this address: requests from any other one, `127.0.0.1`
included, are refused. For development, `pnpm dev` replaces the last two commands.

### Settings

| Name | Meaning |
| --- | --- |
| `API_BASE_URL` | Address of the backend. Only the server uses it. |
| `APP_ORIGIN` | The exact address people open. Must be https, except on this computer. |

Both are checked when the server starts. Neither may begin with `NEXT_PUBLIC_`.

## Test it

```powershell
pnpm typecheck
pnpm lint
pnpm test
```

The browser tests use the installed Chrome, the production build and a stand-in backend with
placeholder texts. They start both by themselves:

```powershell
pnpm build
pnpm test:e2e
```

One run covers desktop and phone, English and Urdu, both themes, and takes several minutes. The 3D
tests run last, one after another. A part of it: `pnpm test:e2e journey --project mobile-ur`.

Against the real backend, with the backend and `pnpm start` running. It asks real questions, so it
uses the language model's quota and takes about six minutes. With `RESULTS` set to a file, every
answer is also written there to be read:

```powershell
pnpm test:real
```

### Beside the prototype

These open the prototype and the site at the same size, in four sizes, both themes and both
languages. They compare the pixels, and the typeface, size, colour and place of every text. The pairs
of pictures and a table go to `design/comparison`:

```powershell
$env:NEXT_PUBLIC_TEST_HOOKS = 1; pnpm build; $env:NEXT_PUBLIC_TEST_HOOKS = $null
pnpm test:compare
node tests/compare/table.ts
```

That build has switches that hold the book still. It goes to `.next-compare` and is never the one that
is served. The whole run takes about an hour; `pnpm test:compare -g "1440x900 day en"` is a part.

## How it fits together

```
browser  ->  Next.js server  /api/...      ->  FastAPI  /api/v1/...
             HttpOnly cookies                  Bearer token
```

| Folder | What is in it |
| --- | --- |
| `src/app` | Pages, and the server layer in `src/app/api` |
| `src/components` | `book` and its pages, `answer`, `chat`, `hadith`, `collections`, `auth`, `layout`, `paper` |
| `src/scene` | The 3D book, the marbled paper, and which paper belongs to a question |
| `src/lib` | API client, session, event stream, language |
| `messages` | Every sentence of the interface, English and Urdu |
| `design` | The design: its rules, the prototype and pictures of it |
| `tests` | `unit`, `e2e`, `compare`, `fixtures` |

- `openapi.json` is the contract. After the backend changes, export it again and run
  `pnpm types:api`:

  ```powershell
  Invoke-WebRequest http://localhost:8000/openapi.json -OutFile openapi.json
  ```

- `src/app/design.css` is the style sheet of the prototype with its numbers. What this site needs
  beyond it stands at the end.
- `src/lib/chat` translates the backend's status words into the three stages of checking. An unknown
  word keeps the stage that is shown.
- One canvas serves the whole site. It only draws while something moves. Without WebGL, and until the
  3D has arrived, the same pages lie flat.
- The paper of a question is made from its words, so the same question always has the same paper.
- Preferences (language, theme, movement, hadith text language) are cookies, so the first page is
  already right.

## Security

- Tokens live only in `HttpOnly`, `SameSite=Lax` cookies. In production they are also `Secure` with
  the `__Host-` prefix. No script in the page can read them.
- Requests that change something need our `Origin` and `application/json`, otherwise 403. Only the
  paths in `src/lib/api/routes.ts` are passed on.
- Each page gets a Content-Security-Policy with a new nonce. Everything from the backend is shown as
  plain text. There is no Markdown and no `dangerouslySetInnerHTML`.
- Tokens, passwords and questions are never written to a log.

## Limits to know about

- **One server process.** The backend ends a session when a refresh token is used twice, so all tabs
  must share one refresh. That sharing lives in the memory of this process. With several processes
  or servers, move the map in `src/lib/auth/refresh.ts` to a shared store such as Redis.
- **Behind a reverse proxy**, let the proxy set `X-Forwarded-For` itself and drop what the visitor
  sent. The backend limits sign-in attempts by this address. Without a proxy a visitor can send any
  value.
- **Safari on `http://localhost`** does not keep `Secure` cookies, so signing in to a production
  build there needs https. Chrome, Edge and Firefox are fine.
- **Answers usually take 15 to 45 seconds**, and about a minute when NVIDIA's free tier limits the calls.
  The page shows the stage the backend is really in, and the hadiths can be read before the explanation
  is finished.
- 262 records of Sahih Muslim have no citation number in the dataset, so they have no page of their
  own.

## Speed

Measured on 27 December 2026 with the production build, in Chrome on a two-core laptop, against the
stand-in backend. "Phone" is Chrome's imitation of a Pixel 7, its processor slowed four times on a
1.6 Mbit/s line with 150 ms delay. **No real phone was used.**

| | Desktop | Slow phone | Aim |
| --- | --- | --- | --- |
| First letters on `/` | 0.3 s | 1.5 s | |
| The opening starts, and Skip works | 1.5 to 2.6 s | not shown, the 3D is too late | |
| The page can be read and used, without Skip | **6.8 to 8.0 s** | **6.1 to 6.2 s** | under 2.5 s |
| Layout shift, `/` and chat | 0 | 0 | under 0.05 |
| Slowest answer to a click or key | 136 to 208 ms, the change of theme | 80 ms | under 200 ms |
| Frames a second once loaded | 60, for moments 35 | 60, for moments 5 while pages are painted | 60, and 30 on a phone |

The headline is late because the design begins with an opening of 5.2 seconds, and waits up to 2.5
seconds for the 3D. Later visits in the same tab get an opening of 2.4 seconds, and reduced motion
gets none. Changing the theme six times
in a row took 120 to 168 ms each on the site, and the same in the prototype.

| JavaScript, compressed | Size | Aim |
| --- | --- | --- |
| `/` and `/about` before anything else | 184 KB | under 200 KB |
| The 3D, loaded afterwards | 155 KB | under 350 KB |
| The checks of the backend's data, loaded afterwards | 30 KB | |
| `/login` and `/register` | **229 KB** | under 200 KB |

The sign-in pages are over the aim: they carry the form and validation libraries the project asks
for. A frame of the opening takes up to 215 drawing calls and 43,000 triangles. The book draws
nothing at all while it is at rest.

## Licences

See [THIRD_PARTY.md](THIRD_PARTY.md).
