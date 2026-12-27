# Third-party work in this project

Nothing was copied from a component library. Packages from npm keep their own licences in
`node_modules`; the ones the website itself uses are MIT.

## Design

The book, the marbled paper and every page follow the design in [design](design/DESIGN.md).
`src/scene/book.ts` and `src/scene/marble.ts` come from `design/prototype/scene.js` and `marble.js`.
All of it is drawn by code: there is no model, picture, texture or calligraphy from anybody else.

## Fonts

Gentium Book Plus, Anek Latin, Amiri, Gulzar, Noto Nastaliq Urdu, Tiro Devanagari Hindi and Anek
Devanagari, all under the [SIL Open Font License 1.1](https://openfontlicense.org). `next/font`
downloads them from Google Fonts while building. After that they are served from our own address, and
no visitor's browser talks to Google.
