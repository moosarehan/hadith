import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

import { answers, ask, bookIsOpen, expect, fromMenu, overflow, signIn, test, wellSet } from "./setup.ts";

async function check(page: Page, name: string) {
  await test.step(name, async () => {
    // Texts that are still fading in would be measured too light. The example in the empty line changes
    // every few seconds, so here it changes at once.
    await page.evaluate(() => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(".ghost{transition:none!important}");
      document.adoptedStyleSheets = [sheet];
    });
    await page.evaluate(() => Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => {}))));
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]).analyze();
    expect(violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => `${node.target.join(" ")} ${node.any[0]?.message ?? ""}`).join(" | ")}`)).toEqual([]);
    expect(await overflow(page), "wider than the window").toBe(0);
    await wellSet(page);
    const small = await page.locator("button:visible, input:visible").evaluateAll((elements) =>
      elements.flatMap((element) => {
        // Nothing behind an open window can be pressed.
        const window = [...document.querySelectorAll("dialog:modal")].at(-1);
        if (window && !window.contains(element)) return [];
        const { width, height } = element.getBoundingClientRect();
        // The design sets these three itself: the language strip, the links of the history, and links inside a sentence.
        const given = element.closest(".seg, .drawer li, .say") !== null;
        const least = given ? 24 : 43.5;
        // What counts is the area that can be pressed, which may be larger than what is seen.
        const { x, y } = element.getBoundingClientRect();
        const pressed = (right: number, down: number) => document.elementFromPoint(x + width / 2 + right, y + height / 2 + down) === element;
        const reach = least / 2 - 0.5;
        if (pressed(0, -reach) && pressed(0, reach) && pressed(-reach, 0) && pressed(reach, 0)) return [];
        return width < least || height < least ? [`${element.tagName} ${element.getAttribute("aria-label") ?? element.textContent} ${Math.round(width)}x${Math.round(height)}`] : [];
      }),
    );
    expect(small, "targets that are too small").toEqual([]);
  });
}

for (const theme of ["light", "night"] as const) {
  test.describe(theme, () => {
    test.use({ theme });

    test("pages for everybody", async ({ page, text }) => {
      await page.goto("/");
      await bookIsOpen(page);
      await check(page, "start");
      await (await fromMenu(page, "how")).click();
      await expect(page.getByRole("dialog", { name: text.book.howTitle })).toBeVisible();
      await check(page, "the marks");
      for (const path of ["/login", "/register", "/about", "/no-such-page"]) {
        await page.goto(path);
        await check(page, path);
      }
      await page.goto("/about");
      const [frame, body] = [await page.locator(".about .frame").boundingBox(), await page.locator(".about .had").boundingBox()];
      expect((frame?.y ?? 0) + (frame?.height ?? 0), "the frame goes around the whole text").toBeGreaterThan((body?.y ?? 0) + (body?.height ?? 0) - 2);
      await page.goto("/login");
      await page.locator(".spread button[type=submit]").click();
      await expect(page.getByText(text.auth.emailInvalid)).toBeVisible();
      await check(page, "form with errors");
    });

    test("pages after signing in", async ({ page }) => {
      await signIn(page);
      await page.goto("/collections");
      await expect(page.locator("#shelf.on")).toBeVisible({ timeout: 20_000 });
      await check(page, "collections");
      await page.locator("[data-collection=muslim]").click();
      await expect(page.locator("#pick")).toBeVisible();
      await page.waitForTimeout(1200);
      await check(page, "one volume");
      for (const path of ["/hadith/muslim/8", "/hadith/bukhari/7", "/hadith/bukhari/999999"]) {
        await page.goto(path);
        await expect(page.locator("h1")).toBeVisible();
        await check(page, path);
      }
    });

    test("answers", async ({ page, text }) => {
      await signIn(page);
      await page.goto("/chat");
      await bookIsOpen(page);
      await ask(page, `very slow answer ${crypto.randomUUID()}`);
      await expect(page.locator("#stage[data-status=searching]")).toBeVisible({ timeout: 20_000 });
      await page.waitForTimeout(1500);
      await check(page, "while searching");
      await page.getByRole("button", { name: text.chat.stop }).click();
      await expect(page.getByText(text.status.stopped)).toBeVisible();
      await check(page, "stopped");
      await ask(page, "every grade");
      await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
      await check(page, "every authenticity");
      await (await fromMenu(page, "mine")).click();
      await expect(page.locator("dialog.drawer li")).toHaveCount(1);
      await check(page, "history");
      await page.getByRole("button", { name: text.chat.delete }).click();
      await expect(page.getByRole("alertdialog")).toBeVisible();
      await check(page, "delete");
      const [title, words] = [await page.locator("#delete-title").boundingBox(), await page.locator("#delete-title + p").boundingBox()];
      expect(words?.y, "the text starts below the title").toBeGreaterThan((title?.y ?? 0) + (title?.height ?? 0));
    });
  });
}

test("fits a very small window, 200% zoom and a phone on its side", async ({ page }) => {
  test.setTimeout(180_000);
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await ask(page, "every grade");
  await expect(answers(page)).toBeVisible({ timeout: 30_000 });
  const chat = page.url();
  // 1280 pixels at 200% zoom are 640. A phone on its side is about 360 high.
  for (const [width, height] of [[360, 640], [320, 568], [640, 400], [740, 360]] as const) {
    await page.setViewportSize({ width, height });
    for (const path of ["/", "/login", "/register", "/about", "/chat", chat, "/collections", "/hadith/bukhari/7"]) {
      await page.goto(path);
      if (path === "/chat" || path === "/") await bookIsOpen(page);
      if (path === "/chat" || path === chat) {
        const field = await page.locator("#question").boundingBox();
        expect(field !== null && field.x >= 0 && field.x + field.width <= width, `question field at ${width}x${height}`).toBe(true);
        if (path === "/chat") expect(field !== null && field.y >= 0 && field.y + field.height <= height, `question field at ${width}x${height}`).toBe(true);
      }
      expect(await overflow(page), `${path} at ${width}`).toBe(0);
      const cut = await page.locator("#read:visible, main:visible").evaluateAll((elements) => elements.some((element) => element.scrollWidth > element.clientWidth + 1));
      expect(cut, `${path} at ${width} scrolls sideways inside`).toBe(false);
    }
  }
});

test("the top line fits a tablet, and leads to the earlier questions", async ({ page }) => {
  test.setTimeout(180_000);
  await signIn(page);
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto("/chat");
  await bookIsOpen(page);
  await ask(page, "patience");
  await expect(answers(page)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".reading #read")).toBeVisible({ timeout: 20_000 });
  const chat = new URL(page.url()).pathname;
  for (const width of [768, 860, 861, 1024]) {
    await page.setViewportSize({ width, height: 1024 });
    for (const path of ["/", chat, "/collections", "/hadith/muslim/8", "/about"]) {
      await page.goto(path);
      await expect(page.locator("header .brand")).toBeVisible();
      expect(await overflow(page), `${path} at ${width}`).toBe(0);
      // The name of the site stays on one line.
      expect((await page.locator("header .brand").boundingBox())?.height, `${path} at ${width}`).toBeLessThan(50);
    }
  }
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto(chat);
  await page.locator("#new").click();
  await page.locator("#mine").click();
  await page.locator("dialog.drawer li a").first().click();
  await expect(page).toHaveURL(new RegExp(`${chat}$`));
});

test("language and theme can be changed on every page, and stay", async ({ page, language, theme }) => {
  test.setTimeout(180_000);
  const other = language === "ur" ? "en" : "ur";
  const dark = theme === "night" ? "light" : "night";
  let [nowLanguage, nowTheme]: [string, string] = [language, theme];
  const change = async (path: string) => {
    await page.goto(path);
    if (path === "/" || path === "/chat") await bookIsOpen(page);
    if (path === "/collections") await expect(page.locator("#shelf.on")).toBeVisible({ timeout: 20_000 });
    // The top line of a conversation depends on how many questions it has.
    if (path.startsWith("/chat/")) await expect(answers(page).last()).toBeVisible();
    [nowLanguage, nowTheme] = [nowLanguage === language ? other : language, nowTheme === theme ? dark : theme];
    await (await fromMenu(page, "lang")).locator(`[lang=${nowLanguage}]`).click();
    await expect(page.locator("html"), path).toHaveAttribute("lang", nowLanguage);
    await expect(page.locator("html"), path).toHaveAttribute("dir", nowLanguage === "ur" ? "rtl" : "ltr");
    await (await fromMenu(page, "lamp")).click();
    await expect(page.locator("html"), path).toHaveAttribute("data-theme", nowTheme);
    expect(await overflow(page), path).toBe(0);
    await page.reload();
    await expect(page.locator("html"), path).toHaveAttribute("lang", nowLanguage);
    await expect(page.locator("html"), path).toHaveAttribute("data-theme", nowTheme);
  };
  for (const path of ["/", "/login", "/register", "/about", "/no-such-page"]) await change(path);
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await ask(page, "patience");
  await expect(answers(page)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".reading #read")).toBeVisible({ timeout: 20_000 });
  const chat = new URL(page.url()).pathname;
  await change(chat);
  // The translation changes with the interface.
  await expect(page.locator(`[data-hadith-text=${nowLanguage}]`).first()).toBeAttached();
  await ask(page, "every grade");
  await expect(answers(page)).toHaveCount(2, { timeout: 20_000 });
  for (const path of [chat, "/chat", "/collections", "/hadith/muslim/8"]) await change(path);
});
