# Third-party work in this project

Packages from npm keep their own licences in `node_modules`. They are MIT, except `lucide-react`
(ISC) and `class-variance-authority` (Apache-2.0). This file lists what was **copied into** the
repository.

## Imported components (7 of at most 8)

All of them were changed: our colours, fonts, corners and shadows, no unused variants, no new
animation package, right-to-left layout, keyboard use, visible focus and reduced motion.

| File in `src/components/imported` | Source | Licence | What else was changed |
| --- | --- | --- | --- |
| `perspective-book.tsx` | Spell UI, [Perspective Book](https://spell.sh/r/perspective-book.json) | MIT, Copyright (c) 2025 Spell UI | Bound on the right, page edges on the left, six cover colours. The embedded 293 KB texture was removed. |
| `citation.tsx` | SmoothUI, [AI Citation](https://smoothui.dev/r/ai-citation.json) | MIT, Copyright (c) 2024 Eduardo Calvo | A real button shaped as a chip instead of a number. The card shows citation and authenticity, opens on focus too and stays inside the window. |
| `button-copy.tsx` | SmoothUI, [Button Copy](https://smoothui.dev/r/button-copy.json) | MIT, Copyright (c) 2024 Eduardo Calvo | Only the way its icon changes was taken. Our own button, words and announcements. |
| `family-drawer.tsx` | Cult UI, [Family Drawer](https://cult-ui.com/r/family-drawer.json) | MIT, Copyright (c) 2023 Jordan-Gilliam | No height animation, so text does not move. Dragged by its handle only, so text can be selected. Gives the focus back. |
| `number-ticker.tsx` | Magic UI, [Number Ticker](https://magicui.design/r/number-ticker.json) | MIT, Copyright (c) Magic UI | A screen reader hears only the final number. Written with our own plural wording. Stands still when movement is switched off. |
| `progressive-blur.tsx` | Magic UI, [Progressive Blur](https://magicui.design/r/progressive-blur.json) | MIT, Copyright (c) Magic UI | Three levels instead of eight. |
| `segmented-control.tsx` | Planes, [Segmented Control](https://useplanes.com/r/segmented-control.json) | [Planes terms](https://useplanes.com/terms), see below | Radio buttons with arrow keys in both directions, and a visible border on the chosen one. |

### Planes

The segmented control is one of the free components, which the terms of Planes call public. They forbid
publishing the source of the paid (Pro) components, for example in a public repository. None of those is
used here. Planes gives no separate licence text for the free ones.

## Base components

`src/components/ui` is based on [shadcn/ui](https://ui.shadcn.com), MIT, Copyright (c) 2023 shadcn.

## Looked at, not used

- Aceternity UI [Liquid Glass](https://ui.aceternity.com/registry/liquid-glass.json) and Magic UI
  [Text Animate](https://magicui.design/r/text-animate.json): in the first design, removed in the
  redesign. A plain solid question box reads better, and the headline is there at once.
- SmoothUI [AI Conversation](https://smoothui.dev/r/ai-conversation.json): it follows the end of the
  text in the same way as our own hook. It would only have added a second button component.
- SmoothUI [AI Prompt Input](https://smoothui.dev/r/ai-prompt-input.json): it does not wait for a
  word that is still being composed, and it is built around attachments, which do not exist here.
- SmoothUI [AI Sources](https://smoothui.dev/r/ai-sources.json): it folds the sources away. Here the
  authenticity of every hadith is always visible.
- Cult UI [Morph Surface](https://cult-ui.com/r/morph-surface.json): it animates width and height,
  so what stands around it moves.
- Craftwork and Park UI: reference only, no code. 8bitcn: not used.

## Fonts

Schibsted Grotesk, Amiri, Noto Nastaliq Urdu and Tiro Devanagari Hindi, all under the SIL Open Font
License 1.1. The files and the licence are in `src/styles/fonts`.

## Drawings and 3D

The tiles, the stars and their shadow are made by code in `src/scene`. No model, picture, texture or
calligraphy from anybody else is used.

## MIT License

Applies to the components marked MIT above, with their own copyright lines.

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
> associated documentation files (the "Software"), to deal in the Software without restriction,
> including without limitation the rights to use, copy, modify, merge, publish, distribute,
> sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or
> substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
> NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
> NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
> DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
> OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
