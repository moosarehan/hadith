import { HADITHS } from "../fixtures/hadiths.ts";
import { answers, ask, BACKEND, expect, isPhone, newEmail, overflow, PASSWORD, signIn, test } from "./setup.ts";

test("from the first question to signing out", async ({ page, text, language }) => {
  const phone = isPhone(page);
  const question = language === "ur" ? `صبر کے بارے میں ${crypto.randomUUID()}` : `Hadith about patience ${crypto.randomUUID()}`;

  // A visitor asks before signing in.
  await page.goto("/");
  await page.getByRole("textbox", { name: text.landing.questionLabel }).fill(question);
  await page.getByRole("button", { name: text.landing.ask, exact: true }).click();
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByText(text.auth.questionKept)).toBeVisible();
  await page.getByRole("link", { name: text.auth.register }).click();
  await expect(page).toHaveURL(/\/register/);
  await page.locator("#email").fill(newEmail());
  await page.locator("#password").fill(PASSWORD);
  await page.locator("form button[type=submit]").click();

  // The question is asked by itself, once.
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/, { timeout: 20_000 });
  await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
  const log = (await (await fetch(`${BACKEND}/test/log`)).json()) as { asked: string[] };
  expect(log.asked.filter((asked) => asked === question)).toHaveLength(1);

  // A small link opens its hadith.
  const weak = HADITHS.daif;
  const link = page.getByRole("button", { name: text.answer.citationLink.replace("{citation}", weak.citation).replace("{authenticity}", text.authenticity.daif) }).first();
  await link.focus();
  await page.keyboard.press("Enter");
  const source = page.locator(`article[data-citation="${weak.citation}"]`);
  await expect(source).toBeVisible();
  await expect(source.getByText(text.authenticity.daif)).toBeVisible();
  const own = language === "ur" ? weak.text_ur : weak.text_en;
  expect(await source.locator("[data-hadith-text]").textContent()).toBe(own);
  await page.getByRole("radio", { name: text.hadith.arabic }).click();
  expect(await source.locator("[data-hadith-text]").textContent()).toBe(weak.text_ar);
  await page.keyboard.press("Escape");
  await expect(link).toBeFocused();
  if (phone) await expect(source).toBeHidden();

  // A follow-up question.
  await ask(page, language === "ur" ? "اور نماز؟" : "And about prayer?");
  await expect(answers(page)).toHaveCount(2, { timeout: 20_000 });
  expect(await overflow(page)).toBe(0);

  // Everything is still there after loading the page again.
  await page.reload();
  await expect(answers(page)).toHaveCount(2);

  // Rename and delete.
  const sidebar = page.locator("[data-sidebar]:visible");
  if (phone) await page.getByRole("button", { name: text.chat.openSidebar }).click();
  await sidebar.locator("[data-options-for]").click();
  await page.getByRole("menuitem", { name: text.chat.rename }).click();
  await page.locator("#conversation-name").fill("[RENAMED]");
  await page.getByRole("button", { name: text.common.save }).click();
  await expect(sidebar.getByRole("link", { name: "[RENAMED]" })).toBeVisible();
  await sidebar.locator("[data-options-for]").click();
  await page.getByRole("menuitem", { name: text.chat.delete }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: text.chat.delete }).click();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(sidebar.getByText(text.chat.noConversations)).toBeVisible();

  // Sign out. The pages of this person are closed again.
  await sidebar.getByRole("button", { name: text.nav.menu }).click();
  await page.getByRole("menuitem", { name: text.nav.signOut }).click();
  await expect(page).toHaveURL(/:\d+\/$/);
  await page.goto("/chat");
  await expect(page).toHaveURL(/\/login\?next=%2Fchat$/);
});

test("asks a question and reads a source with the keyboard alone", async ({ page, text }) => {
  test.skip(isPhone(page), "A phone has no keyboard for this.");
  await signIn(page);
  await page.goto("/chat");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: text.common.skipToContent })).toBeFocused();
  await page.keyboard.press("Enter");
  const example = page.getByRole("button", { name: text.chat.exampleOne });
  for (let step = 0; step < 12 && !(await example.evaluate((element) => element === document.activeElement)); step++) await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
  const first = answers(page).getByRole("button").first();
  for (let step = 0; step < 40 && !(await first.evaluate((element) => element === document.activeElement)); step++) await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.locator("article[data-highlighted]")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(first).toBeFocused();
});

test("the hadiths can be read while the explanation is still being written", async ({ page, text }) => {
  await signIn(page);
  await page.goto("/chat");
  await ask(page, "[QUESTION] slow");
  const found = page.locator("[data-found]");
  await expect(found).toContainText(text.answer.foundWaiting, { timeout: 20_000 });
  await expect(answers(page)).toHaveCount(0);

  const first = found.getByRole("button").first();
  const citation = await first.locator("span").first().innerText();
  await first.click();
  // Beside the chat on a wide screen, in the drawer on a phone.
  const source = page.locator(`article[data-citation="${citation}"]`);
  await expect(source).toBeVisible();

  // The answer appears word by word.
  const draft = page.locator("[data-draft]");
  await expect(draft).toBeVisible({ timeout: 60_000 });
  const before = (await draft.innerText()).length;
  await expect.poll(async () => ((await draft.count()) > 0 ? (await draft.innerText()).length : 0), { intervals: [50] }).toBeGreaterThan(before);

  // The answer takes the list's place without closing what is being read.
  await expect(answers(page)).toHaveCount(1, { timeout: 60_000 });
  await expect(found).toHaveCount(0);
  await expect(source).toBeVisible();
  expect(await overflow(page)).toBe(0);
});
