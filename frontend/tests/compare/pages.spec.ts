import { test, type Page } from "@playwright/test";

import type { Hadith } from "@/lib/api/types";
import en from "../../messages/en.json" with { type: "json" };
import ur from "../../messages/ur.json" with { type: "json" };
import { compare } from "./pair.ts";
import { answer, patience, record, SAMPLES, type Language } from "./sample.ts";
import type { Sample } from "./Sheet.tsx";
import { LOOKS, name, openPages, openPlain, SITE, type Look } from "./views.ts";

const words = { en, ur } as const;
const ARABIC = "[النص العربي كما يعود من الخادم]";
const TRANSLATION = "[Translation exactly as the API returns it]";
const [first, second] = SAMPLES;
if (!first || !second) throw new Error("the sample of the prototype has changed");

/** The Urdu for every English text of the sheet: the site's own words and the prototype's records. */
function inUrdu(): Record<string, string> {
  const pairs: Record<string, string> = {};
  const walk = (left: object, right: object) => {
    for (const [key, value] of Object.entries(left)) {
      const other = (right as Record<string, unknown>)[key];
      if (typeof value === "string" && typeof other === "string") pairs[value] = other;
      else if (typeof value === "object" && typeof other === "object" && other) walk(value as object, other);
    }
  };
  const { book, ...rest } = en;
  const { book: urduBook, ...urduRest } = ur;
  walk(rest, urduRest);
  walk(book, urduBook);
  for (const sample of SAMPLES) Object.assign(pairs, { [sample.cite]: sample.citeUr, [sample.chapter]: sample.chapterUr, [sample.en]: sample.ur, [sample.say]: sample.sayUr });
  return {
    ...pairs,
    "Two hadiths fit this question": "دو احادیث ملیں",
    "Three hadiths share this number": "اس نمبر کی تین احادیث ہیں",
    "We couldn’t verify an explanation, so here is the hadith that fits.": "ہم وضاحت کی تصدیق نہیں کر سکے، اس لیے متعلقہ حدیث پیش ہے۔",
    "Weak (da’if), according to [scholar]": ur.book.daifBy.replace("<name>{scholar}</name>", "[scholar]"),
    "Try other words, or a reference such as": ur.book.tryOther.split("<link>")[0]?.trim() ?? "",
    "This dataset has no English translation for this hadith.": ur.hadith.missingUrdu,
    ".": "۔",
    "Sahih al-Bukhari 1302": "صحیح البخاری 1302",
    "Sahih Muslim 2564": "صحیح مسلم 2564",
    "Sahih Muslim 2564a": "صحیح مسلم 2564a",
  };
}
const URDU = inUrdu();
const isArabic = (text: string) => text !== "" && ARABIC.includes(text);

const placeholder = (parts: Partial<Hadith>): Hadith => ({
  hadith_id: crypto.randomUUID(), citation: "[Citation]", chapter: "[Chapter]", text_ar: ARABIC, text_en: TRANSLATION, text_ur: TRANSLATION,
  authenticity: "sahih_by_collection", authenticity_label: "", grades: [], notices: [], ...parts,
});

function sampleFor(language: Language): Sample {
  return {
    first: { question: "Hadith about patience", answer: patience(language, [first!.id, second!.id]) },
    second: "What about patience in illness?",
    states: [
      { question: "Is there reward in hardship?", answer: answer("evidence_only", { hadiths: [record(second!, language)] }) },
      { question: "Hadith about aeroplanes", answer: answer("not_found") },
      { question: "Hadith about marriage", answer: answer("needs_clarification", { answer: [{ text: "Do you mean choosing a spouse, or the rights of husband and wife?", citations: [] }] }) },
      { question: "Assalamu alaikum", answer: answer("general", { answer: [{ text: "Wa alaikum assalam. What would you like to look up?", citations: [] }] }) },
    ],
    failed: "error",
    boxed: [
      placeholder({ authenticity: "mawdu" }),
      placeholder({ authenticity: "daif", chapter: null, text_en: null, text_ur: null, grades: [{ scholar: "[scholar]", grade: "Daif", grade_class: "daif" }] }),
    ],
  };
}

/** The reference sheet shows the states side by side, without the third column. */
const SHEET = `
  .samples{max-width:1440px;margin:auto} .screen{background:var(--page);position:relative}
  #s3,#s4{padding:44px 24px 52px} #s7{padding:36px 24px 52px}
  .cases .leafgrid{display:block;max-width:none;margin:0} .cases .app{display:none} .cases [data-case]{position:relative}
  #s4 .had{padding:0} #s4 .stop{display:none!important}
  .kit #say{position:static;transform:none;width:auto;max-width:none}`;

/** The sheet names every state in small type above it. Those names are notes for the reader, not part of the page. */
const NOTES: Record<string, string> = {
  evidence_only: "evidence_only", not_found: "not_found: the paper is left uncombed", needs_clarification: "needs_clarification", general: "general: no paper, no frame, no dot",
};
const LEVELS = ["sahih_by_collection", "sahih", "hasan", "daif", "disputed", "mawdu", "ungraded"];

/**
 * On a tablet the sheet lays the authenticity over the first lines of the hadith, its frame ends before
 * the last line, and its top line runs into the name. index.html has the right order for this size, and
 * the site follows it. So here every part of the sheet is compared by itself.
 */
const tablet = ({ width }: Look, selectors: readonly string[]) =>
  width > 760 && width <= 1080 ? { pieces: { why: "part by part: the sheet overlaps itself at this width", selectors, hidden: ".frame, .endmark" } } : {};

async function openSheet(browser: Parameters<typeof openPlain>[0], look: Look): Promise<Page> {
  const page = await openPlain(browser, look, "/sample", { before: { sample: sampleFor(look.language) }, css: SHEET });
  await page.locator("#s7").waitFor();
  await page.evaluate(
    ({ notes, levels }) => {
      for (const element of document.querySelectorAll<HTMLElement>("[data-case]")) {
        const text = notes[element.dataset.case ?? ""];
        if (text === undefined) continue;
        const note = document.createElement("p");
        note.className = "case";
        note.textContent = text;
        (element.querySelector(".bare") ?? element.querySelector("article"))?.prepend(note);
      }
      document.querySelectorAll(".labels td:last-child").forEach((cell, index) => {
        const code = document.createElement("code");
        code.textContent = levels[index] ?? "";
        cell.replaceChildren(code);
      });
    },
    { notes: NOTES, levels: LEVELS },
  );
  await page.waitForTimeout(3200);
  return page;
}

const conversation = (id: number, title: string) => ({ id: `00000000-0000-4000-8000-00000000000${id}`, title, messages: [] });

for (const look of LOOKS) {
  test(`pages ${name(look)}`, async ({ browser }) => {
    const { language } = look;
    const t = words[language];
    const [prototype, sheet] = await Promise.all([openPages(browser, look, URDU), openSheet(browser, look)]);
    /** A section of the reference sheet, by its number. */
    const section = (index: number, inside = "") => `.sheet > section:nth-of-type(${index})${inside}`;

    await compare("pages 1 conversation", look, { page: prototype, root: "#s1" }, { page: sheet, root: "#s1" }, {
      // Higher Urdu lines with less space around them: every line has the same height as in the sheet.
      allowed: (text) => language === "ur" && text === ".stages li",
      ...tablet(look, [".head", ".note", ".had", ".app", ".stages", ".ask-bar"]),
    });
    await compare("pages 3 other answers", look, { page: prototype, root: section(3) }, { page: sheet, root: "#s3" });
    await compare("pages 4 authenticity", look, { page: prototype, root: section(4) }, { page: sheet, root: "#s4" }, {
      // DESIGN.md 5: a text without quotation marks is set in ink. The sheet shows its placeholder in the soft colour.
      // The box is the hadith itself there and stands inside it here. It is measured as ".boxed" and ".warn".
      allowed: (text) => isArabic(text) || text === ".had",
    });
    await compare("pages 7 controls", look, { page: prototype, root: section(7) }, { page: sheet, root: "#s7" }, {
      // One line, centred in index.html and not in the sheet. Its box is as wide as its words, so it looks the same.
      allowed: (text) => [en.book.copied, ur.book.copied].includes(text),
    });
    await sheet.context().close();

    await test.step("history", async () => {
      const titles = ["Hadith about patience", "Walidain ke huqooq", "نماز کی فضیلت", "Show Sahih al-Bukhari 1"];
      const list = titles.map((title, index) => conversation(index + 1, title));
      const page = await openPlain(browser, look, `/chat/${list[0]?.id}`, {
        data: { conversations: list, hadiths: {} },
        // The sheet leaves a margin beside the drawer on a phone too, and has no accounts to sign out of.
        css: "[data-sign-out]{display:none} @media(max-width:760px){html dialog.drawer{width:min(380px,100vw - 48px)!important}} dialog[open]{animation:none!important}",
      });
      if (look.width <= 760) await page.locator("#menu").click();
      else await page.locator("#mine").waitFor({ state: "attached" });
      // On a tablet this button waits on the first page. Its drawer is the same.
      if (await page.locator("#mine").isVisible()) await page.locator("#mine").click();
      else await page.locator("#mine").dispatchEvent("click");
      await page.locator(".drawer li").nth(3).waitFor();
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
      await page.mouse.move(0, 0);
      await page.waitForTimeout(500);
      await compare("pages 2 history", look, { page: prototype, root: ".drawer" }, { page, root: ".drawer" });
      await page.context().close();
    });

    await test.step("sign in", async () => {
      const page = await openPlain(browser, look, "/login", { signedIn: false });
      await page.evaluate(() => sessionStorage.setItem("hl_pending_question", JSON.stringify({ question: "Hadith about patience", conversation: null })));
      await page.reload();
      await page.route(`${SITE}/api/**`, (route) => route.fulfill({ status: 401 }));
      await page.evaluate(() => {
        const mocked = window.fetch;
        window.fetch = async (input, init) =>
          String(input instanceof Request ? input.url : input).includes("/auth/") ? new Response('{"error":{"code":"unauthorized","message":""}}', { status: 401, headers: { "Content-Type": "application/json" } }) : mocked(input, init);
      });
      await page.locator("#email").fill("reader@example.com");
      await page.locator("#password").fill("not-the-password");
      await page.locator("form button[type=submit]").click();
      await page.getByText(t.book.wrongCredentials).waitFor();
      // The sheet shows the message above fields that are still empty.
      await page.evaluate(() => {
        (document.activeElement as HTMLElement | null)?.blur();
        document.querySelectorAll<HTMLInputElement>("#email, #password").forEach((input) => (input.value = ""));
      });
      await page.mouse.move(0, 0);
      await page.waitForTimeout(500);
      await compare("pages 5 sign in", look, { page: prototype, root: ".spread" }, { page, root: ".spread" });
      await page.context().close();
    });

    await test.step("one hadith", async () => {
      const three = ["a", "b", "c"].map((letter) => placeholder({ citation: `Sahih Muslim 2564${letter}` }));
      const page = await openPlain(browser, look, "/hadith/muslim/2564", {
        data: { conversations: [], hadiths: { "muslim/2564": three } },
        // The sheet only draws the first of the three.
        css: '#one{--n:1!important} #one [data-row="1"],#one [data-row="2"]{display:none}',
      });
      await page.locator('#one [data-row="2"]').waitFor({ state: "attached" });
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
      await page.evaluate(() => document.querySelector('#one [data-row="0"]')?.classList.add("last"));
      await page.waitForTimeout(800);
      await compare("pages 6 one hadith", look, { page: prototype, root: "#one" }, { page, root: "#one" }, { allowed: isArabic, ...tablet(look, [".head", ".note", '.had:not([data-row="1"] *,[data-row="2"] *)', '.app:not([data-row="1"] *,[data-row="2"] *)']) });
      await page.context().close();
    });
    await prototype.context().close();
  });
}
