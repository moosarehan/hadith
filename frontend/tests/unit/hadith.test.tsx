import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Apparatus, HadithBody } from "@/components/hadith/Hadith";
import { useOverlays } from "@/components/book/store";
import { hadithPath, parseHadithNumber } from "@/lib/collections";
import { copyText } from "@/lib/hadith";
import { detectLanguage } from "@/lib/i18n/script";
import type { Hadith } from "@/lib/api/types";
import { EXACT, HADITHS, hadith, NO_NUMBER } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";
import en from "@messages/en.json";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }), usePathname: () => "/" }));

const show = (record: Hadith, options?: Parameters<typeof renderApp>[1]) =>
  renderApp(
    <>
      <HadithBody hadith={record} mark="done" />
      <Apparatus hadith={record} mark="done" last />
    </>,
    options,
  );
const text = (language: string) => document.querySelector(`[data-hadith-text="${language}"]`);

describe("hadith text", () => {
  it.each([
    ["en", EXACT.text_en, "ltr"],
    ["ur", EXACT.text_ur, "rtl"],
  ] as const)("shows the Arabic and the %s translation exactly as the API sent them", (language, translation, direction) => {
    show(EXACT, { textLanguage: language });
    expect(text("ar")?.textContent).toBe(EXACT.text_ar);
    expect(text(language)?.textContent).toBe(translation);
    expect(text(language)).toHaveAttribute("lang", language);
    expect(text(language)).toHaveAttribute("dir", direction);
    // Nothing in the translation was turned into an element.
    expect(text(language)?.querySelector("*")).toBeNull();
    expect(document.querySelectorAll("[data-hadith-text]")).toHaveLength(2);
  });

  it("sets the quoted Arabic words apart, without changing a letter", () => {
    const arabic = 'نص "عربي للاختبار" نص';
    show(hadith({ text_ar: arabic }));
    expect(text("ar")?.textContent).toBe(arabic);
    expect(text("ar")?.querySelector("b")?.textContent).toBe('"عربي للاختبار"');
  });

  it.each([
    ["ar", "text_ar", en.hadith.missingArabic],
    ["en", "text_en", en.hadith.missingEnglish],
    ["ur", "text_ur", en.hadith.missingUrdu],
  ] as const)("says so when the %s text is missing", (language, field, message) => {
    show(hadith({ [field]: null }), { textLanguage: language, locale: "en" });
    expect(screen.getByText(message)).toBeVisible();
    expect(text(language)).toBeNull();
  });
});

describe("authenticity", () => {
  it.each([
    ["sahihByCollection", en.book.sahih],
    ["sahih", en.book.sahih],
    ["hasan", en.book.hasan],
    ["daif", en.book.daif],
    ["disputed", en.book.differ],
    ["mawdu", en.book.mawdu],
    ["ungraded", en.book.ungraded],
  ] as const)("%s is written in words, with the citation and every grade", (key, label) => {
    const record = HADITHS[key];
    show(record);
    expect(document.querySelector("[data-authenticity]")).toHaveTextContent(label);
    expect(screen.getByRole("heading", { name: record.citation })).toBeVisible();
    expect(document.body).not.toHaveTextContent(record.hadith_id);
    for (const notice of record.notices) expect(screen.getByText(notice)).toBeVisible();
    for (const { scholar, grade } of record.grades) {
      expect(screen.getByText(scholar, { selector: "dt bdi" }).closest("dt")?.nextElementSibling).toHaveTextContent(grade);
    }
  });

  it("says where a label comes from when it is only the collection's", () => {
    show(HADITHS.sahihByCollection);
    expect(screen.getByText(en.book.byInclusion)).toBeVisible();
  });

  it("keeps the backend's label for a level this page does not know", () => {
    show(hadith({ authenticity: "new_level", authenticity_label: "[NEW LABEL]" }));
    expect(screen.getByText("[NEW LABEL]")).toBeVisible();
  });

  it("puts the warning and the citation before the text of a fabricated hadith", () => {
    show(HADITHS.mawdu);
    const content = document.body.textContent ?? "";
    const positions = [en.book.mawduWarning, HADITHS.mawdu.citation, "[FIXTURE CHAPTER]", "[FIXTURE ARABIC TEXT]", "[FIXTURE ENGLISH TEXT]", "WARNING:"].map((part) => content.indexOf(part));
    expect(positions).not.toContain(-1);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
  });
});

describe("copying", () => {
  it("copies the complete texts with citation, authenticity, warnings and grades", async () => {
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    show({ ...HADITHS.daif, text_ar: EXACT.text_ar, text_en: EXACT.text_en });
    await user.click(screen.getByRole("button", { name: `${en.book.copy}, Sunan Ibn Majah 3` }));
    expect(writeText).toHaveBeenCalledExactlyOnceWith(
      `Sunan Ibn Majah 3\n\n${EXACT.text_ar}\n\n${EXACT.text_en}\n\n${en.book.daif}\nGraded daif (weak).\n[FIXTURE SCHOLAR B]: Da'if`,
    );
    await waitFor(() => expect(useOverlays.getState()).toMatchObject({ said: en.book.copied, saying: true }));
  });

  it("copies the warning of a fabricated hadith with it", async () => {
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    show(HADITHS.mawdu);
    await user.click(screen.getByRole("button", { name: new RegExp(en.book.copy) }));
    expect(writeText.mock.calls[0]?.[0]).toContain(en.book.mawduWarning);
  });

  it("copies the other translation when the chosen one is missing", () => {
    expect(copyText({ ...EXACT, text_ur: null }, "ur", "[LABEL]").startsWith(`Sahih Muslim 8a\n\n${EXACT.text_ar}\n\n${EXACT.text_en}\n\n[LABEL]`)).toBe(true);
  });

  it("says so when the browser does not allow it", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("no"));
    show(EXACT);
    await user.click(screen.getByRole("button", { name: new RegExp(en.book.copy) }));
    await waitFor(() => expect(useOverlays.getState().said).toBe(en.book.copyFailed));
  });
});

describe("hadith pages", () => {
  it.each([
    ["Sahih al-Bukhari 1", "/hadith/bukhari/1"],
    ["Sahih Muslim 8a", "/hadith/muslim/8a"],
    ["Jami at-Tirmidhi 815.2", "/hadith/tirmidhi/815.2"],
    [NO_NUMBER.citation, null],
    ["Unknown Book 3", null],
  ])("%s", (citation, path) => expect(hadithPath(citation)).toBe(path));

  it.each([["1", "1"], [" 8A ", "8a"], ["۱۲", "12"], ["٣b", "3b"], ["402.2", "402.2"], ["", null], ["../x", null], ["1; 2", null]])(
    "reads %j as a hadith number",
    (typed, number) => expect(parseHadithNumber(typed)).toBe(number),
  );
});

it.each([
  ["Patience", "en"],
  ["یہ اردو ہے", "ur"],
  ["نص عربي", "ar"],
  ["हिंदी पाठ", "hi"],
  ["Sabr صبر ke baare mein", "en"],
  ["", "en"],
])("detects the language of %j", (text, language) => expect(detectLanguage(text)).toBe(language));
