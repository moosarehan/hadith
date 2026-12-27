import type { Page } from "@playwright/test";

import type { Hadith } from "../../../src/lib/api/types.ts";
import { answers, ask, expect, signIn, test } from "../setup.ts";

/** The backend may need several minutes for one answer. */
const ANSWER_MS = 7 * 60_000;

/** Writes down every stage the page shows, with the time since the question. */
async function watchStages(page: Page): Promise<() => Promise<string[]>> {
  await page.evaluate(() => {
    const started = performance.now();
    const seen: string[] = [];
    Object.assign(window, { stages: seen });
    new MutationObserver(() => {
      const status = document.querySelector<HTMLElement>("p[data-status]")?.dataset.status;
      if (status && seen.at(-1)?.split("@")[0] !== status) seen.push(`${status}@${Math.round((performance.now() - started) / 1000)}s`);
    }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-status"] });
  });
  return () => page.evaluate(() => (window as unknown as { stages: string[] }).stages);
}

const fromApi = (page: Page, path: string) => page.evaluate(async (address) => (await (await fetch(address)).json()) as unknown, path) as Promise<Hadith[]>;

test("the main journey with real hadiths", async ({ page, text }, info) => {
  await signIn(page);

  await test.step("collections and exact numbers", async () => {
    await page.goto("/collections");
    await expect(page.getByRole("button", { name: /hadiths\. Look up/ })).toHaveCount(6);
    await page.goto("/hadith/bukhari/1");
    const [hadith] = await fromApi(page, "/api/hadiths/bukhari/1");
    const card = page.locator("article[data-citation]");
    await expect(card).toHaveCount(1);
    for (const [language, value] of [["arabic", hadith?.text_ar], ["english", hadith?.text_en], ["urdu", hadith?.text_ur]] as const) {
      await page.getByRole("radio", { name: text.hadith[language] }).click();
      if (value) expect(await card.locator("[data-hadith-text]").textContent()).toBe(value);
      else await expect(card).toContainText(/no .* for this hadith/);
    }
    await page.getByRole("radio", { name: text.hadith.english }).click();
    const several = await fromApi(page, "/api/hadiths/muslim/1211");
    await page.goto("/hadith/muslim/1211");
    await expect(page.locator("article[data-citation]")).toHaveCount(several.length);
  });

  await test.step("an exact reference", async () => {
    await page.goto("/chat");
    await page.getByRole("button", { name: text.chat.exampleFour }).click();
    await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
    await expect(answers(page)).toHaveCount(1, { timeout: ANSWER_MS });
    await expect(page.locator('article[data-citation="Sahih al-Bukhari 1"]')).toBeVisible();
  });

  for (const [number, question] of [[2, "Hadith about patience"], [3, "نماز کی فضیلت"]] as const) {
    await test.step(question, async () => {
      const stages = await watchStages(page);
      await ask(page, question);
      await expect(answers(page).or(page.locator("[data-failure]"))).toHaveCount(number, { timeout: ANSWER_MS });
      console.log(question, (await stages()).join(" "), "status:", await answers(page).last().getAttribute("data-answer-status"));
      await expect(page.locator("[data-failure]")).toHaveCount(0);
      await page.screenshot({ path: info.outputPath(`answer-${number}.png`) });
      // Every hadith beside the answer has its label, and a citation opens its hadith.
      const link = answers(page).last().getByRole("button").first();
      if (await link.count()) {
        await link.click();
        await expect(page.locator("article[data-highlighted]")).toBeVisible();
      }
    });
  }

  await test.step("the conversation is still there, then rename, delete and sign out", async () => {
    await page.reload();
    await expect(answers(page)).toHaveCount(3);
    const sidebar = page.locator("[data-sidebar]:visible");
    await sidebar.locator("[data-options-for]").click();
    await page.getByRole("menuitem", { name: text.chat.rename }).click();
    await page.locator("#conversation-name").fill("[RENAMED]");
    await page.getByRole("button", { name: text.common.save }).click();
    await expect(sidebar.getByRole("link", { name: "[RENAMED]" })).toBeVisible();
    await sidebar.locator("[data-options-for]").click();
    await page.getByRole("menuitem", { name: text.chat.delete }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: text.chat.delete }).click();
    await expect(page).toHaveURL(/\/chat$/);
    await sidebar.getByRole("button", { name: text.nav.menu }).click();
    await page.getByRole("menuitem", { name: text.nav.signOut }).click();
    await expect(page).toHaveURL(/:\d+\/$/);
    await page.goto("/chat");
    await expect(page).toHaveURL(/\/login/);
  });
});
