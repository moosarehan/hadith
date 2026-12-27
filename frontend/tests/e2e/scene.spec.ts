import type { Page } from "@playwright/test";

import { bookIsOpen, expect, signIn, test } from "./setup.ts";

/** These count drawn frames and use the graphics card, so they run one after another. */
test.describe.configure({ mode: "serial" });

/** The very first 3D of a browser that was just started may take longer than the site waits for it. */
test.beforeAll(async ({ browser }) => {
  const page = await browser.newPage();
  await page.goto("/");
  await expect(html(page)).toHaveClass(/lit/, { timeout: 30_000 });
  await page.waitForTimeout(1000);
  await page.close();
});

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Object.assign(window, { draws: 0 });
    for (const name of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"] as const) {
      const draw = WebGL2RenderingContext.prototype[name] as (...args: unknown[]) => void;
      Object.assign(WebGL2RenderingContext.prototype, {
        [name](this: WebGL2RenderingContext, ...args: unknown[]) {
          (window as unknown as { draws: number }).draws++;
          draw.apply(this, args);
        },
      });
    }
  });
});

const draws = (page: Page) => page.evaluate(() => (window as unknown as { draws: number }).draws);

/** Until nothing has been drawn for a second. */
async function rest(page: Page) {
  await expect(async () => {
    const before = await draws(page);
    await page.waitForTimeout(1000);
    expect(await draws(page)).toBe(before);
  }).toPass({ timeout: 20_000 });
}

const loadsScene = async (page: Page) => {
  const urls: string[] = [];
  page.on("response", async (response) => {
    if (!response.url().includes("/_next/static/chunks/")) return;
    if ((await response.text().catch(() => "")).includes("WebGLRenderer")) urls.push(response.url());
  });
  return urls;
};

const html = (page: Page) => page.locator("html");
const field = (page: Page) => page.locator("#question");

test("the book opens, comes to rest and then draws nothing", async ({ page, text }) => {
  await page.goto("/");
  await expect(html(page)).toHaveClass(/opening/, { timeout: 20_000 });
  await expect(page.getByRole("button", { name: text.book.skip })).toBeVisible();
  await bookIsOpen(page);
  await expect(html(page)).not.toHaveClass(/flat/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(field(page)).toBeEditable();
  await rest(page);
  expect(await draws(page)).toBeGreaterThan(50);
});

for (const [how, skip] of [
  ["the Skip button", (page: Page) => page.locator("#skip").click()],
  ["a key", (page: Page) => page.keyboard.press("a")],
  ["a tap", (page: Page) => page.mouse.click(200, 300)],
  ["scrolling", (page: Page) => page.mouse.wheel(0, 200)],
] as const) {
  test(`${how} ends the opening at once`, async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("html.lit.opening")).toBeAttached({ timeout: 20_000 });
    await skip(page);
    await expect(html(page)).not.toHaveClass(/opening/, { timeout: 800 });
    await expect(field(page)).toBeEditable();
    await expect(page.locator("#skip")).toBeHidden();
  });
}

test("with reduced motion the open book is there at once", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.addInitScript(() =>
    addEventListener("DOMContentLoaded", () => {
      const root = document.documentElement;
      new MutationObserver(() => root.classList.contains("lit") && root.classList.contains("opening") && Object.assign(window, { opened: true })).observe(root, { attributes: true });
    }),
  );
  await page.goto("/");
  await bookIsOpen(page);
  expect(await page.evaluate(() => "opened" in window)).toBe(false);
  await expect(field(page)).toBeEditable();
  await expect(page.locator("#replay")).toHaveCount(0);
  await rest(page);
});

test("without WebGL the pages lie flat, and everything works", async ({ page }) => {
  await signIn(page);
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
      return kind.startsWith("webgl") ? null : (original as (...args: unknown[]) => unknown).call(this, kind, ...rest);
    } as typeof original;
  });
  const scene = await loadsScene(page);
  await page.goto("/chat");
  await expect(page.locator("html.flat")).toBeAttached();
  await bookIsOpen(page);
  await field(page).fill("patience");
  await page.keyboard.press("Enter");
  await expect(page.locator(".reading [data-answer-status=answered]")).toBeVisible({ timeout: 30_000 });
  await page.goto("/collections");
  await expect(page.locator("#shelf.on")).toBeVisible();
  await page.locator("[data-collection=muslim]").click();
  await page.locator("#number").fill("8a");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/hadith\/muslim\/8a$/);
  expect(scene).toEqual([]);
  // The line for the question stays on the page in every window.
  for (const [width, height] of [[740, 360], [640, 400], [360, 640], [320, 568], [768, 1024], [1440, 900]] as const) {
    await page.setViewportSize({ width, height });
    await page.goto("/chat");
    await bookIsOpen(page);
    const [sheet, line] = [await page.locator("#left").boundingBox(), await page.locator("#ask .write").boundingBox()];
    if (!sheet || !line) throw new Error("no page");
    expect(line.y >= sheet.y && line.y + line.height <= Math.min(height, sheet.y + sheet.height) && line.x >= sheet.x && line.x + line.width <= sheet.x + sheet.width, `${width}x${height}`).toBe(true);
  }
});

test("a graphics card that fails halfway leaves the pages where they are", async ({ page }) => {
  await page.goto("/");
  await bookIsOpen(page);
  await page.locator("#scene").evaluate((canvas) => (canvas as HTMLCanvasElement).getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext());
  await expect(html(page)).toHaveClass(/flat/);
  await expect(field(page)).toBeEditable();
  await field(page).fill("[QUESTION]");
});

test("a graphics card that fails while a leaf turns does not hold back the answer", async ({ page }) => {
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await expect(html(page)).not.toHaveClass(/flat/);
  await field(page).fill("patience");
  await page.evaluate(() => {
    const canvas = document.querySelector<HTMLCanvasElement>("#scene");
    new MutationObserver((_, observer) => {
      if (!document.documentElement.classList.contains("busy")) return;
      observer.disconnect();
      setTimeout(() => canvas?.getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext(), 150);
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  });
  await page.keyboard.press("Enter");
  await expect(html(page)).toHaveClass(/flat/);
  await expect(page.locator(".reading [data-answer-status=answered]")).toBeVisible({ timeout: 30_000 });
});

test("the page does not wait for 3D that is slow to arrive", async ({ page }) => {
  await page.route("**/_next/static/chunks/*.js", async (route) => {
    const response = await route.fetch();
    const late = (await response.text()).includes("WebGLRenderer");
    if (late) await new Promise((resolve) => setTimeout(resolve, 6000));
    await route.fulfill({ response }).catch(() => {});
  });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(html(page)).toHaveClass(/flat/, { timeout: 6000 });
  await field(page).fill("[QUESTION]", { timeout: 1000 });
});

test("pages lie straight when the 3D gets ready too late", async ({ page }) => {
  await page.addInitScript(() => {
    // The first frame, which the scene draws to time itself, takes three seconds. What the scene
    // wants to do right after it has to wait a little, as on a busy computer.
    const after = window.setTimeout.bind(window);
    Object.assign(window, { setTimeout: (run: TimerHandler, ms?: number, ...rest: unknown[]) => after(run, ms || 50, ...rest) });
    const { readPixels } = WebGL2RenderingContext.prototype;
    let slow = true;
    WebGL2RenderingContext.prototype.readPixels = function (this: WebGL2RenderingContext, ...values: unknown[]) {
      for (const end = performance.now() + (slow ? 3000 : 0); performance.now() < end; );
      slow = false;
      (readPixels as (...values: unknown[]) => void).apply(this, values);
    };
  });
  await page.goto("/");
  await expect(html(page)).toHaveClass(/flat/, { timeout: 20_000 });
  await bookIsOpen(page);
  await page.waitForTimeout(1500);
  expect(await page.locator("#left").evaluate((element) => (element as HTMLElement).style.transform)).toMatch(/^translate\(/);
  await field(page).fill("[QUESTION]");
});

test("one canvas stays alive from page to page", async ({ page }) => {
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await page.locator("#scene").evaluate((canvas) => Object.assign(canvas, { mark: "same" }));
  // The stand-in answers within a second unless it is asked to take its time.
  await field(page).fill("[QUESTION] slow");
  await page.keyboard.press("Enter");
  await expect(page.locator("html.busy #left.on .stages")).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".reading [data-answer-status]")).toBeVisible({ timeout: 40_000 });
  await rest(page);
  await page.locator("#new").click();
  await bookIsOpen(page);
  await expect(page.locator("canvas#scene")).toHaveCount(1);
  expect(await page.locator("#scene").evaluate((canvas) => (canvas as unknown as { mark?: string }).mark)).toBe("same");
});

test("pages that need no 3D do not download it", async ({ page }) => {
  const scene = await loadsScene(page);
  for (const path of ["/login", "/register", "/about"]) {
    await page.goto(path);
    await page.waitForTimeout(1200);
  }
  expect(scene).toEqual([]);
});
