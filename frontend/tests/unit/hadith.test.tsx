import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { copyText } from "@/lib/hadith";
import { HadithCard } from "@/components/hadith/HadithCard";
import { TextLanguageSwitch } from "@/components/hadith/TextLanguageSwitch";
import { hadithPath, parseHadithNumber } from "@/lib/collections";
import { detectLanguage } from "@/lib/i18n/script";
import { EXACT, HADITHS, hadith, NO_NUMBER } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }), usePathname: () => "/" }));

const shownText = () => document.querySelector("[data-hadith-text]")?.textContent;

describe("hadith text", () => {
  it.each([
    ["ar", EXACT.text_ar],
    ["en", EXACT.text_en],
    ["ur", EXACT.text_ur],
  ] as const)("shows the %s text exactly as the API sent it", (language, text) => {
    renderApp(<HadithCard hadith={EXACT} />, { textLanguage: language });
    expect(shownText()).toBe(text);
    expect(document.querySelector("[data-hadith-text]")).toHaveAttribute("lang", language);
    expect(document.querySelector("[data-hadith-text] *")).toBeNull();
  });

  it.each([
    ["ar", "text_ar", "This dataset has no Arabic text for this hadith."],
    ["en", "text_en", "This dataset has no English translation for this hadith."],
    ["ur", "text_ur", "This dataset has no Urdu translation for this hadith."],
  ] as const)("says so when the %s text is missing", (language, field, message) => {
    renderApp(<HadithCard hadith={hadith({ [field]: null })} />, { textLanguage: language, locale: "en" });
    expect(screen.getByText(message)).toBeVisible();
    expect(shownText()).toBeUndefined();
  });

  it("switches language for every hadith and works with the arrow keys", async () => {
    const user = userEvent.setup();
    renderApp(
      <>
        <TextLanguageSwitch />
        <HadithCard hadith={EXACT} />
      </>,
    );
    expect(shownText()).toBe(EXACT.text_en);
    await user.click(screen.getByRole("radio", { name: "Arabic" }));
    expect(shownText()).toBe(EXACT.text_ar);
    await user.keyboard("{ArrowLeft}");
    expect(shownText()).toBe(EXACT.text_ur);
    expect(document.cookie).toContain("hl_text=ur");
  });
});

describe("authenticity", () => {
  it.each([
    ["sahihByCollection", "Sahih (by inclusion in the collection)"],
    ["sahih", "Sahih"],
    ["hasan", "Hasan"],
    ["daif", "Weak (da'if)"],
    ["disputed", "Scholars differ on this hadith"],
    ["mawdu", "Fabricated (mawdu'). Do not attribute this to the Prophet ﷺ"],
    ["ungraded", "No grade available"],
  ] as const)("%s is written in words, with the citation", (key, label) => {
    renderApp(<HadithCard hadith={HADITHS[key]} foldable />);
    const card = screen.getByRole("article");
    expect(card.querySelector("[data-authenticity]")).toHaveTextContent(label);
    expect(within(card).getByRole("heading")).toHaveTextContent(HADITHS[key].citation);
    expect(card).not.toHaveTextContent(HADITHS[key].hadith_id);
    for (const notice of HADITHS[key].notices) expect(within(card).getByText(notice)).toBeVisible();
    for (const grade of HADITHS[key].grades) expect(card).toHaveTextContent(`${grade.scholar}${grade.grade}`);
  });

  it("keeps the backend's label for a level this page does not know", () => {
    renderApp(<HadithCard hadith={hadith({ authenticity: "new_level", authenticity_label: "[NEW LABEL]" })} />);
    expect(screen.getByText("[NEW LABEL]")).toBeVisible();
  });

  it("puts citation, authenticity and warnings before the text", () => {
    renderApp(<HadithCard hadith={HADITHS.mawdu} />);
    const content = screen.getByRole("article").textContent ?? "";
    const order = [HADITHS.mawdu.citation, "Fabricated (mawdu')", "WARNING:", "[FIXTURE ENGLISH TEXT]", "[FIXTURE CHAPTER]", "[FIXTURE SCHOLAR A]"];
    const positions = order.map((part) => content.indexOf(part));
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
    expect(positions).not.toContain(-1);
  });
});

describe("copying", () => {
  const labels = { authenticity: "[LABEL]", authenticityLabel: "Authenticity", grades: "Grades" };

  it("copies the complete text with citation, authenticity, warnings and grades", async () => {
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    renderApp(<HadithCard hadith={{ ...HADITHS.daif, text_en: EXACT.text_en }} foldable />);
    await user.click(screen.getByRole("button", { name: /^Copy Sunan Ibn Majah 3/ }));
    const copied = writeText.mock.calls[0]?.[0] ?? "";
    expect(copied.startsWith(`${EXACT.text_en}\n\n`)).toBe(true);
    expect(copied).toContain("Sunan Ibn Majah 3\nAuthenticity: Weak (da'if)\nGraded daif (weak).\nGrades: [FIXTURE SCHOLAR B]: Da'if");
    expect(await screen.findByText("Copied")).toBeVisible();
  });

  it("copies every text that exists when the chosen one is missing", () => {
    const copied = copyText({ ...EXACT, text_ur: null }, "ur", labels);
    expect(copied.startsWith(`${EXACT.text_ar}\n\n${EXACT.text_en}\n\nSahih Muslim 8a`)).toBe(true);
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
