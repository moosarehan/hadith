import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import type { Browser, BrowserContext, Page, Route } from "@playwright/test";

import { mockApi, type MockData } from "./mock.ts";
import { patience, QUESTION, type Language } from "./sample.ts";

export interface Look {
  width: number;
  height: number;
  language: Language;
  night: boolean;
}

export const PROTOTYPE = process.env.PROTOTYPE_URL ?? "http://localhost:4321";
export const SITE = process.env.SITE_URL ?? "http://localhost:5184";

export const SIZES = [
  { width: 1536, height: 730 },
  { width: 1440, height: 900 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
] as const;

/** Every size, by day and night, in English and Urdu. */
export const LOOKS: readonly Look[] = SIZES.flatMap((size) => (["en", "ur"] as const).flatMap((language) => [false, true].map((night) => ({ ...size, language, night }))));
export const name = ({ width, height, language, night }: Look) => `${width}x${height} ${night ? "night" : "day"} ${language}`;

/** The seconds of the opening that are compared. */
export const SECONDS = [0.9, 2.3, 3.45, 4.05, 5.2] as const;

/** The pauses of the prototype's scripted checking. Holding one of them holds that stage. */
export const STAGES = [
  { name: "searching", pause: 420, status: "searching" },
  { name: "checking hadiths", pause: 600, status: "checking hadiths" },
  { name: "comparing", pause: 950, status: "verifying" },
] as const;

/**
 * Google Fonts sends Windows a version of the same typefaces with hints for coarse screens. DESIGN.md 3
 * asks for next/font, which always gets the version without them. As this browser, the prototype gets
 * the same files as the site.
 */
const BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/104.0.0.0 Safari/537.36";

/** Typefaces of the prototype come from Google. They are fetched once, so a slow network cannot leave a page without them. */
const FONTS = "node_modules/.cache/compare-fonts";
async function keepFont(route: Route) {
  const file = `${FONTS}/${createHash("sha256").update(route.request().url()).digest("hex")}`;
  if (!existsSync(`${file}.json`)) {
    const response = await route.fetch({ maxRetries: 3 });
    if (!response.ok()) throw new Error(`no typeface from ${route.request().url()}: ${response.status()}`);
    mkdirSync(FONTS, { recursive: true });
    writeFileSync(file, await response.body());
    writeFileSync(`${file}.json`, JSON.stringify({ "content-type": response.headers()["content-type"], "access-control-allow-origin": "*" }));
  }
  await route.fulfill({ body: readFileSync(file), headers: JSON.parse(readFileSync(`${file}.json`, "utf8")) as Record<string, string> });
}

async function context(browser: Browser, { width, height }: Look): Promise<BrowserContext> {
  const made = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1, userAgent: BROWSER });
  await made.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, keepFont);
  return made;
}

/**
 * The same switches on both sides: the book stands still, moving pictures are drawn at full size,
 * and the example in the empty line does not change.
 */
async function freeze(page: Page, night: boolean) {
  await page.addInitScript((dark) => {
    Object.assign(window, { HOLD: 1, FINE: 1, NIGHT: dark });
    // Both sides draw the paper smaller when a drawing took long. A clock that stands still while
    // something is drawn keeps it at full size on both, however busy the computer is.
    const clock = performance.now.bind(performance);
    let now: number | undefined;
    performance.now = () => {
      if (now === undefined) {
        now = clock();
        queueMicrotask(() => (now = undefined));
      }
      return now;
    };
    const every = window.setInterval.bind(window);
    const after = window.setTimeout.bind(window);
    Object.assign(window, {
      setInterval: (run: TimerHandler, ms?: number, ...rest: unknown[]) => (ms === 3600 ? 0 : every(run, ms, ...rest)),
      setTimeout: (run: TimerHandler, ms?: number, ...rest: unknown[]) => (ms !== undefined && ms === (window as { PAUSE?: number }).PAUSE ? 0 : after(run, ms, ...rest)),
    });
  }, night);
}

/**
 * On a busy computer the browser sometimes has no 3D to give, and both sides then show flat pages.
 * Two flat pages say nothing about the book, so the page is opened again until the book is there.
 */
async function withBook(page: Page, address: string) {
  for (let attempt = 1; ; attempt++) {
    await page.goto(address);
    await page.waitForFunction(() => document.documentElement.classList.contains("lit"));
    if (await page.evaluate(() => Boolean((window as unknown as Hooked).proto.book) && !document.documentElement.classList.contains("flat"))) return;
    if (attempt === 3) throw new Error(`no 3D at ${address}`);
  }
}

const settled = (page: Page) => page.evaluate(async () => void (await document.fonts.ready));

export async function openPrototype(browser: Browser, look: Look): Promise<Page> {
  const page = await (await context(browser, look)).newPage();
  await freeze(page, look.night);
  await withBook(page, `${PROTOTYPE}/`);
  if (look.language === "ur") await page.evaluate(() => document.querySelector<HTMLElement>("#lang [lang=ur]")?.click());
  await settled(page);
  return page;
}

/** The window is as high as the whole sheet, so that every section can be seen at once. */
const TALL = 6000;

/**
 * pages.html is only written in English. For Urdu its words are replaced, in the open page, by the
 * Urdu ones of the site. Its files and its styles stay as they are.
 */
export async function openPages(browser: Browser, look: Look, urdu: Record<string, string>): Promise<Page> {
  const page = await (await context(browser, { ...look, height: TALL })).newPage();
  await page.goto(`${PROTOTYPE}/pages`);
  await page.waitForFunction(() => document.querySelectorAll("[data-turn] .had, [data-q] canvas").length > 5);
  await page.evaluate(
    ({ language, night, urdu }) => {
      const root = document.documentElement;
      root.classList.toggle("dim", night);
      root.lang = language;
      root.dir = language === "ur" ? "rtl" : "ltr";
      if (language !== "ur") return;
      // The marked words of a translation stand at another place in the other language.
      document.querySelectorAll("p.tr").forEach((text) => (text.textContent = text.textContent));
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
        const parent = node.parentElement;
        if (!parent || parent.closest("h2:not(.label h2), script, style, .seg")) continue;
        const other = urdu[node.data.trim()];
        if (other !== undefined && other !== node.data.trim()) node.data = node.data.replace(node.data.trim(), () => other);
        // What a person wrote keeps its own language, as the Urdu question does in the English sheet.
        else if (/[A-Za-z]/.test(node.data)) {
          const own = parent.closest<HTMLElement>("li[data-q], .label h2, .tag b, .ch, .say, .bare h3");
          // On the site the question stands where the sheet has the note "error".
          if (node.data === "error") parent.dir = "ltr";
          if (own) own.lang = "en";
          own?.querySelectorAll("span").forEach((buttons) => (buttons.lang = "ur"));
          if (own && !own.matches(".ch")) own.dir = "ltr";
        }
      }
      document.querySelectorAll("input").forEach((input) => (input.placeholder = urdu[input.placeholder] ?? input.placeholder));
      document.querySelectorAll(".seg").forEach((choice) => {
        choice.classList.add("ur");
        choice.querySelectorAll("button").forEach((button) => button.setAttribute("aria-checked", String(button.lang === "ur")));
      });
    },
    { ...look, urdu },
  );
  await settled(page);
  await page.waitForTimeout(500);
  return page;
}

/** Any page of the site that is not the book, in a window that is as high as the page. */
export async function openPlain(browser: Browser, look: Look, path: string, { data, signedIn = true, before, css = "" }: { data?: MockData; signedIn?: boolean; before?: Record<string, unknown>; css?: string } = {}): Promise<Page> {
  const page = await (await siteContext(browser, look, signedIn)).newPage();
  await page.context().addCookies([{ name: "hl_locale", value: look.language, url: SITE }]);
  await page.setViewportSize({ width: look.width, height: TALL });
  await freeze(page, look.night);
  await mockApi(page, data);
  await page.addInitScript(
    ([values, style]) => {
      Object.assign(window, values);
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(style);
      document.adoptedStyleSheets = [sheet];
    },
    [before ?? {}, css] as const,
  );
  await page.goto(`${SITE}${path}`);
  await settled(page);
  return page;
}

export async function siteContext(browser: Browser, look: Look, signedIn = true): Promise<BrowserContext> {
  const made = await context(browser, look);
  const secure = process.env.SITE_IS_DEV !== "1";
  await made.addCookies([
    { name: "hl_locale", value: "en", url: SITE },
    { name: "hl_theme", value: look.night ? "night" : "light", url: SITE },
    ...(signedIn ? [{ name: `${secure ? "__Host-" : ""}hl_refresh`, value: "test", domain: new URL(SITE).hostname, path: "/", secure }] : []),
  ]);
  return made;
}

export async function openSite(browser: Browser, look: Look, path = "/", data?: MockData, signedIn = true): Promise<Page> {
  const page = await (await siteContext(browser, look, signedIn)).newPage();
  await freeze(page, look.night);
  await mockApi(page, data);
  if (path === "/" || path === "/chat" || path === "/collections") await withBook(page, `${SITE}${path}`);
  else await page.goto(`${SITE}${path}`);
  // The prototype starts in English. Switching here as well keeps its chance numbers in step.
  if (look.language === "ur") {
    await page.evaluate(() => document.querySelector<HTMLElement>(".seg [lang=ur]")?.click());
    await page.waitForFunction(() => document.documentElement.lang === "ur");
  }
  await settled(page);
  return page;
}

interface Hooks {
  book: { seek: (state: object) => void } | null;
  finish: () => void;
  check: (text: string) => unknown;
  toShelf: () => unknown;
  choose: (index: number) => unknown;
}
type Hooked = Window & { proto: Hooks; PAUSE?: number; answers: { send: (event: string, data: unknown) => void; open: boolean } };

const rest = (page: Page, ms: number) => page.waitForTimeout(ms);

export const opening = async (page: Page, seconds: number) => {
  await page.evaluate((intro) => (window as unknown as Hooked).proto.book?.seek({ intro }), seconds);
  await rest(page, 650);
};

export const home = async (page: Page) => {
  await page.evaluate(() => (window as unknown as Hooked).proto.finish());
  await rest(page, 1500);
};

export async function prototypeChecking(page: Page, language: Language, pause: number) {
  await home(page);
  await page.evaluate(
    ([text, stop]) => {
      const hooked = window as unknown as Hooked;
      hooked.PAUSE = stop;
      void hooked.proto.check(text);
    },
    [QUESTION[language], pause] as const,
  );
  const last = { 420: 0, 600: 1, 950: 2 }[pause] ?? 0;
  await page.waitForFunction((index) => {
    const items = [...document.querySelectorAll("#found li")];
    if (items.length === 0) return false;
    return index === 0 ? items.every((item) => item.classList.contains("in")) : index === 1 ? items.every((item) => item.classList.contains("said")) : document.querySelectorAll("#found .mark.done").length === 3;
  }, last);
  await rest(page, 2600);
}

export async function siteChecking(page: Page, language: Language, stage: number) {
  await home(page);
  await page.evaluate((text) => void (window as unknown as Hooked).proto.check(text), QUESTION[language]);
  await page.waitForFunction(() => (window as unknown as Hooked).answers.open);
  for (const { status } of STAGES.slice(0, stage + 1)) {
    await page.evaluate((word) => (window as unknown as Hooked).answers.send("status", { status: word }), status);
    await page.locator("#stage").waitFor();
    await rest(page, stage === 0 ? 100 : 60);
  }
  await page.waitForFunction(() => document.querySelector("#left")?.classList.contains("on") && document.documentElement.classList.contains("busy"));
  await rest(page, 4200);
}

export async function prototypeAnswer(page: Page, language: Language) {
  await prototypeChecking(page, language, 420);
  await page.evaluate(() => (window as unknown as Hooked).proto.finish());
  await rest(page, 2600);
}

export async function siteAnswer(page: Page, language: Language) {
  await siteChecking(page, language, 2);
  await page.evaluate((data) => (window as unknown as Hooked).answers.send("done", data), patience(language));
  await page.locator("[data-answer-status]").waitFor();
  await page.waitForFunction(() => document.querySelector(".reading #read") !== null);
  await rest(page, 2600);
}

export const shelf = async (page: Page) => {
  await home(page);
  await page.evaluate(() => void (window as unknown as Hooked).proto.toShelf());
  await page.waitForFunction(() => document.querySelector("#shelf")?.classList.contains("on"));
  await rest(page, 3200);
};

export const volume = async (page: Page, index: number) => {
  await page.evaluate((which) => void (window as unknown as Hooked).proto.choose(which), index);
  await page.locator("#pick").waitFor();
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await rest(page, 1800);
};
