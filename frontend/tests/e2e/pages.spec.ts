import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

import { answers, ask, expect, isPhone, overflow, signIn, test } from "./setup.ts";

async function check(page: Page, name: string) {
  await test.step(name, async () => {
    // Texts that are still fading in would be measured too light.
    await page.evaluate(() => Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => {}))));
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]).analyze();
    expect(violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => `${node.target.join(" ")} ${node.any[0]?.message ?? ""}`).join(" | ")}`)).toEqual([]);
    expect(await overflow(page), "wider than the window").toBe(0);
    const small = await page.locator("button:visible, input:visible, select:visible, textarea:visible, [role=radio]:visible").evaluateAll((elements) =>
      elements.flatMap((element) => {
        const { width, height } = element.getBoundingClientRect();
        const inText = element.closest("[data-answer-status] p, [data-citations]") !== null;
        return !inText && (width < 43.5 || height < 43.5) ? [`${element.tagName} ${element.getAttribute("aria-label") ?? element.textContent} ${Math.round(width)}x${Math.round(height)}`] : [];
      }),
    );
    expect(small, "targets under 44 pixels").toEqual([]);
  });
}

for (const theme of ["light", "night"] as const) {
  test.describe(theme, () => {
    test.use({ theme });

    test("pages for everybody", async ({ page, text }) => {
      await page.goto("/");
      await check(page, "start");
      for (const path of ["/login", "/register", "/about", "/no-such-page"]) {
        await page.goto(path);
        await check(page, path);
      }
      await page.goto("/login");
      await page.locator("form button[type=submit]").click();
      await expect(page.getByText(text.auth.emailInvalid)).toBeVisible();
      await check(page, "form with errors");
    });

    test("pages after signing in", async ({ page, text }) => {
      await signIn(page);
      await page.goto("/chat");
      await expect(page.locator("#question")).toBeVisible();
      await check(page, "new question");
      for (const path of ["/collections", "/hadith/muslim/8", "/hadith/bukhari/7", "/hadith/bukhari/999999"]) {
        await page.goto(path);
        await expect(page.getByText(text.common.loading, { exact: true })).toHaveCount(0);
        await check(page, path);
      }
    });

    test("answers and sources", async ({ page, text }) => {
      await signIn(page);
      await page.goto("/chat");
      await ask(page, `very slow answer ${crypto.randomUUID()}`);
      await expect(page.locator("p[data-status=searching]")).toBeVisible({ timeout: 20_000 });
      await check(page, "while searching");
      await page.getByRole("button", { name: text.chat.stop }).click();
      await expect(page.getByText(text.status.stopped)).toBeVisible();
      await ask(page, "every grade");
      await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
      // At the end of the thread, so that no link happens to lie half under the question bar.
      await page.locator("#content").evaluate((element) => element.scrollTo(0, element.scrollHeight));
      await check(page, "every authenticity");
      await answers(page).getByRole("button").first().click();
      await expect(page.locator("article[data-citation]").first()).toBeVisible();
      await check(page, "open source");
      if (isPhone(page)) {
        await page.keyboard.press("Escape");
        await page.getByRole("button", { name: text.chat.openSidebar }).click();
        await expect(page.locator("[data-sidebar]:visible")).toBeVisible();
        await check(page, "conversations");
      }
    });
  });
}

test("fits a very small window, 200% zoom and a phone on its side", async ({ page }) => {
  await signIn(page);
  await page.goto("/chat");
  await ask(page, "every grade");
  await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
  const chat = page.url();
  // 1280 pixels at 200% zoom are 640. A phone on its side is about 360 high.
  for (const [width, height] of [[320, 568], [640, 400], [740, 360]] as const) {
    await page.setViewportSize({ width, height });
    for (const path of ["/", "/login", "/register", "/about", "/chat", chat, "/collections", "/hadith/bukhari/7"]) {
      await page.goto(path);
      if (path === "/chat" || path === chat) {
        const field = await page.locator("#question").boundingBox();
        expect(field && field.y >= 0 && field.y + field.height <= height, `question field at ${width}x${height}`).toBe(true);
      }
      expect(await overflow(page), `${path} at ${width}`).toBe(0);
    }
  }
});
