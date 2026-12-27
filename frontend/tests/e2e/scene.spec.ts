import type { Page } from "@playwright/test";

import { expect, isPhone, signIn, test } from "./setup.ts";

/** These count drawn frames and use the graphics card, so they run one after another. */
test.describe.configure({ mode: "serial" });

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
const hero = (page: Page) => page.locator("[data-hero]");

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

test("the 3D star takes over from the drawn one, then rests without drawing", async ({ page, text }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Read the hadith behind the answer\.$/);
  await expect(page.getByRole("textbox", { name: text.landing.questionLabel })).toBeEditable();
  await expect(hero(page)).toHaveAttribute("data-hero", "3d", { timeout: 20_000 });
  await rest(page);
  expect(await draws(page)).toBeGreaterThan(50);

  const report = await page.locator("canvas").evaluate((canvas) => {
    canvas.dispatchEvent(new Event("scene:report"));
    return JSON.parse((canvas as HTMLCanvasElement).dataset.report ?? "{}") as { calls: number; triangles: number };
  });
  expect(report.calls).toBeLessThan(60);
  expect(report.triangles).toBeLessThan(80_000);
});

test("tiles answer the pointer and come to rest again", async ({ page }) => {
  test.skip(isPhone(page), "A phone has no pointer that hovers.");
  await page.goto("/");
  await expect(hero(page)).toHaveAttribute("data-hero", "3d", { timeout: 20_000 });
  await rest(page);
  const before = await draws(page);
  const box = await hero(page).boundingBox();
  expect(box).not.toBeNull();
  await page.mouse.move((box?.x ?? 0) + (box?.width ?? 0) * 0.3, (box?.y ?? 0) + (box?.height ?? 0) * 0.3, { steps: 8 });
  await expect.poll(() => draws(page)).toBeGreaterThan(before);
  await page.mouse.move(5, 5);
  await rest(page);
});

test("with reduced motion the drawn star stays, without 3D", async ({ page, text }) => {
  const scene = await loadsScene(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("textbox", { name: text.landing.questionLabel })).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(hero(page)).toHaveAttribute("data-hero", "drawn");
  expect(scene).toEqual([]);
  await expect(page.locator("canvas")).toHaveCount(0);
});

test("without WebGL the drawn star is shown", async ({ page, text }) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
      return kind.startsWith("webgl") ? null : (original as (...args: unknown[]) => unknown).call(this, kind, ...rest);
    } as typeof original;
  });
  await page.goto("/");
  await expect(page.getByRole("textbox", { name: text.landing.questionLabel })).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(hero(page)).toHaveAttribute("data-hero", "drawn");
  await expect(hero(page).locator("svg")).toBeVisible();
  await expect(page.locator("canvas")).toHaveCount(0);
});

test("a graphics card that fails halfway leaves the drawn star", async ({ page }) => {
  await page.goto("/");
  await expect(hero(page)).toHaveAttribute("data-hero", "3d", { timeout: 20_000 });
  await page.locator("canvas").evaluate((canvas) => (canvas as HTMLCanvasElement).getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext());
  await expect(hero(page)).toHaveAttribute("data-hero", "drawn");
  await expect(hero(page).locator("svg")).toBeVisible();
  await expect(page.locator("canvas")).toHaveCount(0);
});

test("the page does not wait for 3D that is slow to arrive", async ({ page, text }) => {
  await page.route("**/_next/static/chunks/*.js", async (route) => {
    const response = await route.fetch();
    const late = (await response.text()).includes("WebGLRenderer");
    if (late) await new Promise((resolve) => setTimeout(resolve, 3500));
    await route.fulfill({ response }).catch(() => {});
  });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("textbox", { name: text.landing.questionLabel }).fill("[QUESTION]", { timeout: 2500 });
  await expect(hero(page)).toHaveAttribute("data-hero", "drawn");
  await expect(hero(page)).toHaveAttribute("data-hero", "3d", { timeout: 20_000 });
});

test("one canvas stays alive from page to page", async ({ page, text }) => {
  test.skip(isPhone(page), "The working star is drawn on a phone.");
  await signIn(page);
  await page.goto("/");
  await expect(hero(page)).toHaveAttribute("data-hero", "3d", { timeout: 20_000 });
  await page.locator("canvas").evaluate((canvas) => Object.assign(canvas, { mark: "same" }));
  await page.getByRole("link", { name: text.nav.ask, exact: true }).click();
  await expect(page.locator("#question")).toBeVisible();
  // The stand-in answers within a second unless it is asked to take its time.
  await page.locator("#question").fill("[QUESTION] very slow");
  await page.keyboard.press("Enter");
  await expect(page.locator("[data-scene=working][data-shown=true]")).toBeVisible({ timeout: 20_000 });
  await expect(page.locator("canvas")).toHaveCount(1);
  expect(await page.locator("canvas").evaluate((canvas) => (canvas as unknown as { mark?: string }).mark)).toBe("same");
});

test("pages that need no 3D do not download it", async ({ page }) => {
  const scene = await loadsScene(page);
  for (const path of ["/login", "/register", "/about"]) {
    await page.goto(path);
    await page.waitForTimeout(1200);
  }
  expect(scene).toEqual([]);
});
