import type { Hadith } from "@/lib/api/types";

/**
 * Placeholders only. Hadith text is never written or invented here, not even as sample data.
 * The Arabic and Urdu placeholders say "sample Arabic text" and "sample Urdu text".
 */
export const ARABIC = "[FIXTURE ARABIC TEXT] [نص عربي للاختبار]";
export const ENGLISH = "[FIXTURE ENGLISH TEXT]";
export const URDU = "[FIXTURE URDU TEXT] [آزمائشی اردو متن]";

export function hadith(overrides: Partial<Hadith> = {}): Hadith {
  return {
    hadith_id: "internal:bukhari:1",
    citation: "Sahih al-Bukhari 1",
    chapter: "[FIXTURE CHAPTER]",
    text_ar: ARABIC,
    text_en: ENGLISH,
    text_ur: URDU,
    authenticity: "sahih_by_collection",
    authenticity_label: "Sahih (by inclusion in the collection)",
    grades: [],
    notices: [],
    ...overrides,
  };
}

export const HADITHS = {
  sahihByCollection: hadith(),
  sahih: hadith({
    hadith_id: "internal:abudawud:1",
    citation: "Sunan Abi Dawud 1",
    authenticity: "sahih",
    authenticity_label: "Sahih",
    grades: [{ scholar: "[FIXTURE SCHOLAR A]", grade: "Sahih", grade_class: "sahih" }],
  }),
  hasan: hadith({
    hadith_id: "internal:tirmidhi:2",
    citation: "Jami at-Tirmidhi 2",
    authenticity: "hasan",
    authenticity_label: "Hasan",
    grades: [{ scholar: "[FIXTURE SCHOLAR A]", grade: "Hasan Sahih", grade_class: "hasan" }],
  }),
  daif: hadith({
    hadith_id: "internal:ibnmajah:3",
    citation: "Sunan Ibn Majah 3",
    authenticity: "daif",
    authenticity_label: "Daif (weak)",
    notices: ["Graded daif (weak)."],
    grades: [{ scholar: "[FIXTURE SCHOLAR B]", grade: "Da'if", grade_class: "daif" }],
  }),
  disputed: hadith({
    hadith_id: "internal:nasai:4",
    citation: "Sunan an-Nasai 4",
    authenticity: "disputed",
    authenticity_label: "Disputed between scholars",
    notices: ["Scholars disagree about the authenticity of this report."],
    text_ur: null,
    grades: [
      { scholar: "[FIXTURE SCHOLAR A]", grade: "Sahih", grade_class: "sahih" },
      { scholar: "[FIXTURE SCHOLAR B]", grade: "Da'if", grade_class: "daif" },
    ],
  }),
  mawdu: hadith({
    hadith_id: "internal:tirmidhi:5",
    citation: "Jami at-Tirmidhi 5",
    authenticity: "mawdu",
    authenticity_label: "Mawdu (fabricated)",
    notices: ["WARNING: at least one scholar grades this report mawdu (fabricated)."],
    grades: [{ scholar: "[FIXTURE SCHOLAR A]", grade: "Mawdu'", grade_class: "mawdu" }],
  }),
  ungraded: hadith({
    hadith_id: "internal:ibnmajah:6",
    citation: "Sunan Ibn Majah 6",
    authenticity: "ungraded",
    authenticity_label: "No usable grade",
    notices: ["No usable grade is available for this report."],
  }),
} satisfies Record<string, Hadith>;

/** Odd spacing, tag-like text and marks that must reach the screen unchanged. */
export const EXACT = hadith({
  hadith_id: "internal:muslim:8a",
  citation: "Sahih Muslim 8a",
  text_ar: "[FIXTURE  ARABIC TEXT]\u200f «نص» ",
  text_en: "[FIXTURE ENGLISH TEXT]  two  spaces , <b>not bold</b> ﷺ … end",
  text_ur: "[FIXTURE URDU TEXT]\u200c ﴿متن﴾ ",
});

export const LONG = hadith({
  hadith_id: "internal:bukhari:7",
  citation: "Sahih al-Bukhari 7",
  text_en: Array.from({ length: 260 }, (_, index) => `[FIXTURE ENGLISH TEXT part ${index + 1}]`).join(" "),
});

export const NO_NUMBER = hadith({
  hadith_id: "internal:muslim:none",
  citation: "Sahih Muslim, citation number unavailable (dataset no. 12)",
});
