import { mkdirSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

import en from "../../messages/en.json" with { type: "json" };
import ur from "../../messages/ur.json" with { type: "json" };
import { boxes, differences, measure } from "./measure.ts";
import { difference, save, type Box } from "./pictures.ts";
import type { Look } from "./views.ts";

/** Fewer than one pixel in a hundred may differ. */
const LIMIT = 1;
export const FOLDER = "design/comparison";

export interface Result {
  view: string;
  size: string;
  theme: "day" | "night";
  language: Look["language"];
  /** All pixels count, also those of an allowed difference. */
  raw: number;
  /** Without the parts that section 8 of DESIGN.md allows to differ. The same as `raw` when there are none. */
  percent: number;
  allowed: string | null;
  compared: number;
  problems: string[];
}

export interface Side {
  page: Page;
  /** The part of the page that is compared. Everything in the window when it is left out. */
  root?: string;
}

interface Rules {
  /** Texts that only one side has, and why that is right. */
  allowed?: (text: string, side: "prototype" | "site") => boolean;
  /** Texts that stand further along their line, because of a text that only one side has. */
  moved?: (text: string) => boolean;
  /** Parts that DESIGN.md allows to differ: they are left out of the second number. */
  cover?: { why: string; prototype: string; site: string };
  /** Parts that are compared one by one, because the sheet itself does not hold them apart at this size. */
  pieces?: { why: string; selectors: readonly string[]; hidden: string };
}

/** "New question" stands before the words of an account, so it moves along. */
const BEFORE = [en, ur].map(({ book }) => book.newQuestion);
/** What the site has to have and a prototype without accounts does not: its history, and signing in. */
const ACCOUNT = [en, ur].flatMap(({ book }) => [book.yourQuestions, book.signIn]);

async function area({ page, root }: Side, selector: string): Promise<Box[]> {
  return page.evaluate(
    ([all, whole]) => {
      const origin = whole ? document.querySelector(whole)?.getBoundingClientRect() : undefined;
      return [...document.querySelectorAll(all)].flatMap((element) => {
        const { x, y, width, height } = element.getBoundingClientRect();
        return width > 0 && height > 0 ? [{ x: x - (origin?.x ?? 0), y: y - (origin?.y ?? 0), width, height }] : [];
      });
    },
    [selector, root ?? ""] as const,
  );
}

/**
 * A part of the page may start between two pixels, and the letters are drawn accordingly. Both parts
 * are brought into the window, and the one of the site is moved by that fraction of a pixel.
 */
async function align(prototype: Side, site: Side) {
  const [from, to] = await Promise.all(
    [prototype, site].map(({ page, root }) =>
      page.evaluate((selector) => {
        const element = selector ? document.querySelector(selector) : null;
        element?.scrollIntoView({ block: "start", behavior: "instant" });
        const { x, y } = element?.getBoundingClientRect() ?? { x: 0, y: 0 };
        return { x: x - Math.round(x), y: y - Math.round(y) };
      }, root ?? ""),
    ),
  );
  if (!site.root || !from || !to) return;
  await site.page.evaluate(
    ([selector, x, y]) => {
      const element = document.querySelector<HTMLElement>(selector);
      if (!element) return;
      const { position, marginTop } = getComputedStyle(element);
      if (position === "fixed") element.style.marginTop = `${parseFloat(marginTop) + y}px`;
      else if (position !== "absolute") Object.assign(element.style, { position: "relative", left: `${x}px`, top: `${y}px` });
    },
    [site.root, from.x - to.x, from.y - to.y] as const,
  );
}

const picture = async ({ page, root }: Side, most = Infinity) => {
  if (!root) return page.screenshot();
  const clip = await page.locator(root).boundingBox();
  if (!clip) throw new Error(`nothing to see in ${root}`);
  return page.screenshot({ clip: { x: Math.round(clip.x), y: Math.round(clip.y), width: Math.round(clip.width), height: Math.min(most, Math.round(clip.height)) } });
};

/** Waits until the page looks the same twice. On a busy computer a movement takes longer than planned. */
async function still({ page }: Side) {
  let before = await page.screenshot();
  for (let tries = 0; tries < 12; tries++) {
    await page.waitForTimeout(250);
    const now = await page.screenshot();
    if (now.equals(before)) return;
    before = now;
  }
}

/** Names the parts on both sides, and then shows one at a time. */
async function inPieces(prototype: Side, site: Side, { selectors, hidden }: NonNullable<Rules["pieces"]>, may: (text: string, side: "prototype" | "site") => boolean) {
  const sides = [prototype, site];
  const [names = [], others = []] = await Promise.all(
    sides.map(({ page, root }) =>
      page.evaluate(
        ([whole, kinds, never]) => {
          const inside = document.querySelector(whole);
          inside?.querySelectorAll<HTMLElement>(never).forEach((element) => (element.style.visibility = "hidden"));
          return kinds.flatMap((kind) => [...(inside?.querySelectorAll<HTMLElement>(kind) ?? [])].map((element, index) => (element.dataset.piece = `${kind.split(":")[0]} ${index + 1}`)));
        },
        [root ?? "body", selectors, hidden] as const,
      ),
    ),
  );
  const problems = names.join() === others.join() ? [] : [`the parts are ${names.join(", ")} -> ${others.join(", ")}`];
  let [count, pixels, compared] = [0, 0, 0];
  for (const name of names.filter((one) => others.includes(one))) {
    const root = `[data-piece="${name}"]`;
    const [left, right] = sides.map(({ page }) => ({ page, root })) as [Side, Side];
    for (const { page } of sides)
      await page.evaluate((shown) => document.querySelectorAll<HTMLElement>("[data-piece]").forEach((element) => (element.style.visibility = element.dataset.piece === shown ? "visible" : "hidden")), name);
    await align(left, right);
    // A part fills its row, and the rows may be of different height. The space below the last line does not count.
    const most = Math.min(...(await Promise.all(sides.map(({ page }) => page.locator(root).evaluate((element) => Math.round(element.getBoundingClientRect().height))))));
    const found = difference(await picture(left, most), await picture(right, most));
    count += found.count;
    pixels += found.pixels;
    const texts = await Promise.all(sides.map(({ page }) => measure(page, root)));
    compared += texts[0]?.length ?? 0;
    problems.push(...differences(texts[0] ?? [], texts[1] ?? [], may).map((problem) => `${name}: ${problem}`));
  }
  for (const { page } of sides)
    await page.evaluate(() =>
      document.querySelectorAll<HTMLElement>("[data-piece]").forEach((element) => {
        element.style.visibility = "";
        delete element.dataset.piece;
      }),
    );
  return { percent: (count / pixels) * 100, problems, compared };
}

/** Compares the pixels, the texts and the boxes of one view, and keeps the pictures and the numbers. */
export async function compare(view: string, look: Look, prototype: Side, site: Side, { allowed = () => false, moved = () => false, cover, pieces }: Rules = {}) {
  const size = `${look.width}x${look.height}`;
  const theme = look.night ? "night" : "day";
  await align(prototype, site);
  if (!prototype.root) await Promise.all([still(prototype), still(site)]);
  const pictures = [await picture(prototype), await picture(site)] as const;
  const whole = difference(...pictures);
  const covered = cover ? [...(await area(prototype, cover.prototype)), ...(await area(site, cover.site))] : [];
  let percent = cover ? difference(...pictures, covered).percent : whole.percent;
  const may = (text: string, side: "prototype" | "site") => ACCOUNT.includes(text) || allowed(text, side);
  const texts = await Promise.all([prototype, site].map(({ page, root }) => measure(page, root ?? "body")));
  const shapes = await Promise.all([prototype, site].map(({ page, root }) => boxes(page, root ?? "body")));
  const shifted = (text: string) => BEFORE.includes(text) || moved(text);
  let problems = [...differences(texts[0] ?? [], texts[1] ?? [], may, shifted), ...differences(shapes[0] ?? [], shapes[1] ?? [], may)];
  let compared = (texts[0]?.length ?? 0) + (shapes[0]?.length ?? 0);
  if (pieces) ({ percent, problems, compared } = await inPieces(prototype, site, pieces, may));
  const result: Result = { view, size, theme, language: look.language, raw: whole.percent, percent, allowed: pieces?.why ?? cover?.why ?? null, compared, problems };
  const folder = `${FOLDER}/${size}/${theme}-${look.language}`;
  mkdirSync(folder, { recursive: true });
  const name = view.replace(/[^\w.]+/g, "-");
  await save(`${folder}/${name}.jpg`, [...pictures, whole.picture]);
  writeFileSync(`${folder}/${name}.json`, JSON.stringify(result, null, 1));
  await test.step(`${view}: ${percent.toFixed(3)}%, ${problems.length} problems`, async () => {
    expect.soft(percent, `${view} ${size} ${theme} ${look.language}: pixels that differ, in percent`).toBeLessThan(LIMIT);
    expect.soft(problems, `${view} ${size} ${theme} ${look.language}: type, colours and places`).toEqual([]);
  });
}
