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

export async function ask(page: Page, question: string): Promise<void> {
  await page.locator("#question").fill(question);
  await page.locator("#question").press("Enter");
}

export const answers = (page: Page) => page.locator("[data-answer-status]");

/** How far the page is wider than the window. */
export const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

export const isPhone = (page: Page) => (page.viewportSize()?.width ?? 0) < 1024;
