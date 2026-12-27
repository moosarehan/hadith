# Hadith Lens: build exactly this design

You are redesigning an existing Next.js app. The design is finished. **Your job is to move it into this codebase, not to reinterpret it.** The code in `design/prototype` is the design: reuse it, keep its numbers, and only change what React, TypeScript and this project's structure require. If something here cannot work in this codebase, tell me. Do not replace it with your own idea.

**Keep unchanged:** API calls and types, login, cookies and CSRF checks, the stream reader, routes, data fetching, existing translations (you may add keys), and what the tests check. No backend changes.

**If an earlier prompt or design document is in this repository,** this file replaces its parts about design direction, component libraries, the opening animation, the 3D scene, the star that shows progress, motion, and the chat layout. Its rules about hadith text, security, streaming, accessibility and speed still apply.

## 1. What is in this folder

| Path | What it is |
|---|---|
| `prototype/index.html` | The interactive prototype: opening, home, checking, answer, collections, Urdu, night, phone |
| `prototype/pages.html` | Everything the prototype does not show: a conversation with several questions, history, every other answer state, authenticity labels, sign in, one hadith, controls |
| `prototype/design.css` | All colours, type and components. The single source of truth for styling |
| `prototype/scene.js` | The 3D book and the shelf. Written for three 0.188, the version this project uses |
| `prototype/marble.js` | The marbled paper generator. No dependencies |
| `prototype/sample.js` | Sample data. Do not ship it, except the paper chosen for each collection and `paperFor()` |
| `screens/` | What the result must look like |

Run it before you write code (PowerShell, from the project root). Opening the files by double-click does not work.

```powershell
npx serve design/prototype -l 4321
```

Then open `http://localhost:4321` and `http://localhost:4321/pages.html`.

## 2. The idea, and the rules that keep it together

A hand-bound hadith manuscript lies on pale stone. Sun falls on it through a jali, the pierced stone screen. The cover is black goatskin with a pressed pattern and no gold. Inside: white pages, black and red ink, and marbled paper (abri).

1. The interface is black, white and one red. **All other colour comes from marbled paper**, never from buttons, backgrounds or icons.
2. **One frame for everything**, the class `.ruled`: a heavy black rule, a hairline outside, a red hairline inside. Pages, labels, panels, dialogs, the follow-up bar and the mobile menu all use it.
3. Corners are square. The only circles are the marks.
4. Red always means something: a citation, a thread, the words a note rests on, the dot, an error, a delete button.
5. The same question always gets the same paper (`paperFor`). Each collection has its own fixed paper (`BOOKS` in `sample.js`).
6. An empty circle means "found". A dot inside means "compared with its text". Nothing else gets a dot.
7. No shadows on interface parts, except the title label on marbled paper and the flat spread.

Do not add: blue, gold, gradients, glass, rounded cards, pills, icons used as decoration, small labels above headings, all-caps text, fade-up on scroll, or a component library's own styling.

## 3. Tokens

| Token | Day | Night | Use |
|---|---|---|---|
| `--stone` | `#cdccc8` | `#2c2926` | Behind everything |
| `--page` | `#fafaf9` | `#1d1a18` | Pages, panels |
| `--ink` | `#161514` | `#ece6db` | Text |
| `--soft` | `#5a5751` | `#b3ab9e` | Secondary text, the chain of narrators |
| `--red` | `#a3231c` | `#ec8672` | See rule 4 |
| `--line` | `#161514` | `#8f877b` | Rules and frames |
| `--hide` / `--on` | `#1b1917` / `#f7f5f1` | `#ece6db` / `#1d1a18` | Solid button and its text |
| `--hair`, `--tint` | see `design.css` | see `design.css` | Hairlines, wash behind key words |

Day is the default. A white label stays white at night, with black text.

| Script | Reading text and headings | Interface |
|---|---|---|
| Latin | Gentium Book Plus 400 and 700 | Anek Latin 400 to 700 |
| Arabic | Amiri | Amiri |
| Urdu | Gulzar, then Noto Nastaliq Urdu | Gulzar |
| Hindi | Tiro Devanagari Hindi | Anek Devanagari |

- Load all of them with `next/font/google`, so they are served from our own domain and the current CSP keeps working.
- **Put Amiri after Gentium and after Anek in the font stack.** Neither contains ﷺ, and that sign appears in 23,149 of the English hadith texts.
- Keep Noto Nastaliq Urdu as the fallback for Urdu: Gulzar lacks a few characters that the dataset uses.
- Sizes, line heights and letter spacing are in `design.css`. Nothing is smaller than 13.5 px. Never clip Urdu or Arabic.

## 4. Screens

| Route | Build it from |
|---|---|
| `/` | `index.html`: opening, then home. The label on the marbled paper lists the real collections and counts |
| `/chat`, `/chat/[id]` | `index.html` answer view, and `pages.html` section 1 for several questions |
| History | `pages.html` section 2, a drawer from the start side. On phones it covers the width |
| Other answer states, errors | `pages.html` section 3 |
| Authenticity labels and warnings | `pages.html` section 4 |
| `/login`, `/register`, 404 | `pages.html` section 5, the flat spread. No 3D code on these routes |
| `/hadith/[collection]/[citation]` | `pages.html` section 6 |
| `/collections`, `/collections/[collection]` | `index.html`: the shelf, and one volume picked up |
| `/about` | A reading page in the same frame, using the text of the "How answers are checked" dialog plus the label table |

Anything not listed follows the same frame, type and controls.

### How an API answer becomes a page

- Each question is one leaf: a band of its marbled paper with the title label, then the hadiths in the centre column.
- Each statement in `answer` is a note in the margin beside the first hadith it cites, joined to it by a red thread. If it cites more, draw a thread to each. Several statements on one hadith stack in the same row.
- Hadiths follow the order in which the answer first cites them. Hadiths no statement cites come last, without a note and with an empty circle.
- The right column holds the authenticity, each scholar's grade with its square, and "Copy hadith".
- The chain of narrators is in `--soft` and the quoted words in `--ink`. Split at the first and last quotation mark. If there are none, set all of it in `--ink`. Never change a character.
- Below 1080 px the right column moves under its hadith. Below 760 px each note sits above its hadith with a red line on top.
- Stay on the checking view until `done` arrives, then show the finished page. Notes must not jump around while someone reads. `general` answers have no paper and may stream as plain text.

## 5. Marbled paper

`sheet({ seed, paper, comb, w, h, zoom, made, into })` draws one sheet into a canvas.

| Use | Size and `zoom` |
|---|---|
| Band above an answer | 1400 × 700, `zoom: .62`, shown with `object-fit: cover` |
| History swatch | 112 × 112, `zoom: .16` |
| Sign-in panel, book lining | full sheet, `zoom: 1` |

- Port it as one small client component. The canvas is `aria-hidden`.
- `made` runs from 0 (loose colour) to 1 (finished) and **is the progress indicator while an answer is checked**. Connect it to real `status` events only:

| Event | `made` moves to | Text |
|---|---|---|
| searching | .34 | Searching six collections |
| checking hadiths | .72 | Checking which hadiths fit your question |
| verifying, then `done` | 1 | Comparing each note with its hadith |
| not found, clarification | stays at .34 | See `pages.html` section 3 |

If a stage is slow, the paper waits at its limit. It never loops. If the backend searches again, it goes back.

## 6. The 3D book

- **Port `scene.js` as it is** into one typed module, for example `src/scene/book.ts`. Do not rewrite it in React Three Fiber: shadows, timing and the text pinned to the page all depend on its single render loop. Afterwards remove `@react-three/fiber` and `@react-three/drei` if nothing else uses them.
- Mount it once, in a client component loaded with `next/dynamic` and `ssr: false`, shared by `/`, `/chat` and `/collections`. Create it in an effect and call `book.dispose()` in the cleanup.
- `await book.ready` before the opening. Until then show the stone, the header and the waiting circle. If it is not ready within 2.5 seconds, show the flat spread and skip the opening.

| Call | Use |
|---|---|
| `open(5.2)` | First visit. `open(2.4)` later in the same session |
| `jump(INTRO)` | Skip: any key, tap, scroll or the Skip button |
| `turn()`, then `dive(1)` | A question asked from the home page: the leaf turns, then the camera goes into the answer |
| `volumes(list)`, `shelf(1)`, `hover(i)`, `pick(i)`, `pick(null)` | Collections |
| `flip(true)` | Right-to-left order for Urdu |
| `setNight(true)` | Theme |
| `stop(true)` | While someone reads. No frames are drawn |
| `onframe(fn)` | Gives the page corners on screen. `fit()` and `place()` in `index.html` pin real HTML to them. Keep the whole-pixel snap, it keeps text sharp |

- All text on the pages is real HTML. Only the collection titles on the labels are drawn into the scene. **Hadith text never goes into the 3D scene.**
- Keep the sizes of `layout()`. They were tuned for desktop, tablet, phone and a phone held sideways.

**Speed.** I develop on an Intel HD 620 laptop. In a test scene its GPU needed about 34 ms per frame at 1800 × 1125 and 15 ms at 1440 × 900. So `scene.js` uses four kinds of lit material, no environment map, no `MeshPhysicalMaterial` and no post-processing. It redraws shadows only when something moves, draws moving frames smaller and the resting frame at full size, and draws nothing when nothing moves. Keep all of that.

**Upgrading three.** `scene.js` edits two of three's own shader texts, for the soft shadows and the brightness curve. Pin `three` to 0.188.x. After any upgrade it throws a clear error if those texts changed.

## 7. Motion

The opening, in seconds: light rises 0 to 1.1, star pieces settle 0.15 to 2.0, the red dot lands at 1.9, the flap folds back 2.2 to 3.35, the cover opens **to the right** 2.85 to 4.45, three leaves turn 3.1 to 4.9, the camera comes down 2.9 to 5.2, the text appears at 4.3.

Also keep: the headline soaking into the paper (`soak`), the question lifting off the line as ink (`lift`), the changing example in the empty field, dragging the pointer through the marbled lining, threads drawing themselves (`sew`), volumes rising on hover. Everything else is 120 to 300 ms. With `prefers-reduced-motion`, all of it is off and nothing is missing.

## 8. Two things the API does not send today

1. **The list of found and crossed-out hadiths** in the prototype's checking view. The backend sends stages only, so build the three-stage version from `pages.html` section 1. Never invent entries.
2. **The red line over the words a note rests on** (`.key`). It needs exact character positions from the backend. Until the API returns them, leave it out. Do not guess the words in the browser.

If you think a small backend addition is worth it, describe it to me first.

## 9. Order of work

Stop after each phase. Take screenshots at 1536 × 730, 1440 × 900 and 390 × 844, put them next to the matching file in `screens/`, list every difference, fix them, then show me.

1. Tokens, fonts, frame, buttons, fields, header, dialog, flat spread, sign in, 404, about. Both themes, English and Urdu.
2. Marbled paper, the answer page, every answer state, one hadith, conversation, history.
3. The checking view, driven by real events.
4. The 3D book: opening, home, leaf turn, fallback without WebGL.
5. The shelf of collections.
6. Remove the old design: its tokens, fonts, tiles, scene files, unused library components and packages. Then run all tests and measure speed.

**Done when** someone who has seen the prototype cannot tell the two apart, hadith text on screen and in the clipboard is identical to the API value, every page works by keyboard and without WebGL, there is no sideways scroll at 360 px, and no text falls below 4.5:1 contrast.
