import { EXACT, HADITHS } from "../fixtures/hadiths.ts";
import { answers, ask, BACKEND, bookIsOpen, expect, fromMenu, isPhone, newEmail, overflow, PASSWORD, signIn, test, wellSet } from "./setup.ts";

test("from the first question to signing out", async ({ page, context, text, language }) => {
  const question = language === "ur" ? `صبر کے بارے میں ${crypto.randomUUID()}` : `Hadith about patience ${crypto.randomUUID()}`;

  // A visitor asks before signing in.
  await page.goto("/");
  await bookIsOpen(page);
  await page.getByRole("textbox", { name: text.book.label }).fill(question);
  await page.getByRole("button", { name: text.book.ask, exact: true }).click();
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByText(text.book.savedNote)).toBeVisible();
  await expect(page.locator(".tag")).toContainText(question);
  await page.getByRole("link", { name: text.book.register }).click();
  await expect(page).toHaveURL(/\/register/);
  await page.locator("#email").fill(newEmail());
  await page.locator("#password").fill(PASSWORD);
  await page.locator(".spread button[type=submit]").click();

  // The question is asked by itself, once, and its page opens when the answer is there.
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/, { timeout: 20_000 });
  await expect(answers(page)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".reading #read")).toBeVisible({ timeout: 20_000 });
  const log = (await (await fetch(`${BACKEND}/test/log`)).json()) as { asked: string[] };
  expect(log.asked.filter((asked) => asked === question)).toHaveLength(1);

  // A weak hadith is shown in full, with its warning, and is copied exactly.
  const weak = HADITHS.daif;
  const card = page.locator(`section[data-citation="${weak.citation}"]`);
  await card.scrollIntoViewIfNeeded();
  await expect(card.locator("[data-warning=daif]")).toBeVisible();
  const own = language === "ur" ? weak.text_ur : weak.text_en;
  expect(await card.locator("[data-hadith-text=ar]").textContent()).toBe(weak.text_ar);
  expect(await card.locator(`[data-hadith-text=${language}]`).textContent()).toBe(own);
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.getByRole("button", { name: `${text.book.copy}, ${weak.citation}` }).click();
  await expect(page.getByText(text.book.copied)).toBeVisible();
  const copied = (await page.evaluate(() => navigator.clipboard.readText())).replaceAll("\r\n", "\n");
  expect(copied.startsWith(`${weak.citation}\n\n${weak.text_ar}\n\n${own}\n\n${text.book.daif}`)).toBe(true);

  // A note leads to its hadith.
  await page.locator("[data-note]").first().focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("[data-citation]").first()).toBeInViewport();

  // A follow-up question gets its own leaf.
  await ask(page, language === "ur" ? "اور نماز؟" : "And about prayer?");
  await expect(answers(page)).toHaveCount(2, { timeout: 20_000 });
  await expect(page.locator("[data-turn]")).toHaveCount(2);
  expect(await overflow(page)).toBe(0);
  await wellSet(page);

  // Everything is still there after loading the page again.
  await page.reload();
  await expect(answers(page)).toHaveCount(2);
  await wellSet(page);

  // Rename and delete.
  const drawer = page.getByRole("dialog", { name: text.book.yourQuestions });
  await (await fromMenu(page, "mine")).click();
  await drawer.getByRole("button", { name: text.chat.rename }).click();
  await expect(page.locator("#conversation-name")).toBeFocused();
  await page.locator("#conversation-name").fill("[RENAMED]");
  await page.getByRole("button", { name: text.common.save }).click();
  await expect(drawer.getByRole("link", { name: "[RENAMED]" })).toBeVisible();
  await drawer.getByRole("button", { name: text.chat.delete }).click();
  const question2 = page.getByRole("alertdialog");
  await expect(question2.getByRole("button", { name: text.common.cancel })).toBeFocused();
  await question2.getByRole("button", { name: text.chat.delete }).click();
  await expect(page).toHaveURL(/\/chat$/);
  await bookIsOpen(page);

  // Sign out. The pages of this person are closed again.
  await (await fromMenu(page, "mine")).click();
  await expect(drawer.getByText(text.chat.noConversations)).toBeVisible();
  await drawer.getByRole("button", { name: text.nav.signOut }).click();
  await expect(page).toHaveURL(/:\d+\/$/);
  await page.goto("/chat");
  await expect(page).toHaveURL(/\/login\?next=%2Fchat$/);
});

test("asks, reads and opens a hadith with the keyboard alone", async ({ page, text }) => {
  test.skip(isPhone(page), "A phone has no keyboard for this.");
  await signIn(page);
  await page.goto("/chat");
  const focused = (selector: string) => page.locator(selector).evaluate((element) => element === document.activeElement);
  const tabTo = async (selector: string, most = 40) => {
    for (let step = 0; step < most && !(await focused(selector)); step++) await page.keyboard.press("Tab");
    await expect(page.locator(selector)).toBeFocused();
  };
  await bookIsOpen(page);
  await tabTo(".hop", 2);
  await page.keyboard.press("Enter");
  await tabTo("#question");
  await page.keyboard.type("patience");
  await page.keyboard.press("Enter");
  await expect(page.locator(".reading #read")).toBeVisible({ timeout: 30_000 });
  await tabTo("[data-note='0']");
  await page.keyboard.press("Enter");

  // The explanation of the marks opens and closes, and the focus goes back.
  await tabTo("#how", 60);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: text.book.howTitle })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#how")).toBeFocused();

  // The shelf: a volume, its number, its hadith.
  await tabTo("#coll", 60);
  await page.keyboard.press("Enter");
  await expect(page.locator("#shelf.on")).toBeVisible({ timeout: 20_000 });
  await tabTo("[data-collection=muslim]", 60);
  await page.keyboard.press("Enter");
  await expect(page.locator("#number")).toBeFocused({ timeout: 10_000 });
  await page.keyboard.type("8a");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/hadith\/muslim\/8a$/);
  expect(await page.locator("[data-hadith-text=ar]").first().textContent()).toBe(EXACT.text_ar);
});

test("every other answer and every error keeps the question and says what happened", async ({ page, text }) => {
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await ask(page, "general");
  await expect(answers(page)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".reading #read")).toBeVisible({ timeout: 20_000 });
  const last = page.locator("[data-turn]").last();
  for (const [question, status] of [["evidence", "evidence_only"], ["not found", "not_found"], ["clarify", "needs_clarification"], ["every grade", "answered"]] as const) {
    await ask(page, question);
    await expect(last).toHaveAttribute("data-answer-status", status, { timeout: 20_000 });
    await expect(last.locator("[data-question]")).toContainText(question);
  }
  for (const [question, failure] of [["fail", "generic"], ["drop this", "dropped"], ["busy", "busy"], ["quota", "quota"], ["unavailable", "unavailable"], ["rate limit", "rateLimited"]] as const) {
    // The stand-in backend refuses each question only once.
    const asked = `${question} ${crypto.randomUUID().slice(0, 8)}`;
    await ask(page, asked);
    await expect(last).toHaveAttribute("data-failure", failure, { timeout: 20_000 });
    await expect(last.locator("[data-question]")).toContainText(asked);
    await expect(last.getByRole("heading", { name: text.book.failed })).toBeVisible();
  }
  const again = last.getByRole("button", { name: text.common.tryAgain });
  await expect(again).toBeDisabled();
  await expect(again).toBeEnabled({ timeout: 10_000 });
  await again.click();
  await expect(last).toHaveAttribute("data-answer-status", "answered", { timeout: 20_000 });
  expect(await overflow(page)).toBe(0);
});
