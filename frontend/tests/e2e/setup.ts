import { test as base, expect, type Page } from "@playwright/test";

import en from "../../messages/en.json" with { type: "json" };
import ur from "../../messages/ur.json" with { type: "json" };

export interface TestOptions {
  language: "en" | "ur";
  theme: "light" | "night";
}

export const BACKEND = "http://127.0.0.1:8098";

/** Every page is watched: an error in the console, or something the security policy blocked, fails the test. */
export const test = base.extend<TestOptions & { text: typeof en; problems: string[] }>({
  language: ["en", { option: true }],
  theme: ["light", { option: true }],
  text: async ({ language }, use) => use(language === "ur" ? ur : en),
  problems: async ({}, use) => use([]),
  context: async ({ context, language, theme, baseURL, problems }, use) => {
    await context.addCookies(Object.entries({ hl_locale: language, hl_theme: theme }).map(([name, value]) => ({ name, value, url: baseURL ?? "" })));
    context.on("page", (page) => {
      page.on("pageerror", (error) => problems.push(String(error)));
      page.on("console", (message) => {
        // A refused request is also written to the console. The pages show it in their own words.
        if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) problems.push(message.text());
      });
    });
    await use(context);
    expect(problems).toEqual([]);
  },
});

export { expect };

export const newEmail = () => `e2e-${crypto.randomUUID()}@example.com`;
export const PASSWORD = "test-only-password";

/** Signs a new person in from a page that has no 3D. */
export async function signIn(page: Page): Promise<void> {
  await page.goto("/about");
  const status = await page.evaluate(
    async (body) => (await fetch("/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body })).status,
    JSON.stringify({ email: newEmail(), password: PASSWORD }),
  );
  expect(status).toBe(201);
}

/** Waits until the pages of the book are there. Before that the opening may still be playing. */
export const bookIsOpen = (page: Page) => expect(page.locator("html.lit:not(.opening) #left.on")).toBeVisible({ timeout: 20_000 });

/** The text of every answer has the width the design gives it, and all leaves lie below each other. */
export async function wellSet(page: Page) {
  const narrow = await page.locator("[data-turn] .had:visible, [data-turn] .head:visible").evaluateAll((elements) =>
    elements.flatMap((element) => {
      const { x, width } = element.getBoundingClientRect();
      const middle = Math.abs(x + width / 2 - innerWidth / 2) / innerWidth;
      return width < Math.min(innerWidth * 0.55, 480) || middle > 0.2 ? [`${element.className} ${Math.round(width)} wide at ${Math.round(x)}`] : [];
    }),
  );
  expect(narrow, "text without room").toEqual([]);
  // The frame goes around every hadith with its grades. The closing words stand below it.
  const cut = await page.locator("[data-turn]:has(> .frame):has(.had):visible").evaluateAll((turns) =>
    turns.flatMap((turn) => {
      const end = (selector: string) => Math.max(...[...turn.querySelectorAll(selector)].map((element) => element.getBoundingClientRect().bottom));
      const [frame, text, made] = [end(":scope > .frame"), Math.max(end(".had"), end(".app")), turn.querySelector(":scope > .made")?.getBoundingClientRect().top];
      return frame < text - 3 || (made !== undefined && made < frame) ? [`frame ends at ${Math.round(frame)}, text at ${Math.round(text)}, closing words begin at ${Math.round(made ?? 0)}`] : [];
    }),
  );
  expect(cut, "frame that does not fit").toEqual([]);
}

/** A button of the top line. On a phone it waits behind "Menu". */
export async function fromMenu(page: Page, id: "mine" | "how" | "lamp" | "lang" | "coll") {
  const button = page.locator(`#${id}`);
  if (!(await button.isVisible())) await page.locator("#menu:visible, .fold > button:visible").first().click();
  return button;
}

export async function ask(page: Page, question: string): Promise<void> {
  await page.locator("#question").fill(question);
  await page.locator("#question").press("Enter");
}

export const answers = (page: Page) => page.locator("[data-answer-status]");

/** How far the page is wider than the window. */
export const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

export const isPhone = (page: Page) => (page.viewportSize()?.width ?? 0) < 1024;
