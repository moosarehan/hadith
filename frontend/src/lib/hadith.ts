import type { Hadith } from "@/lib/api/types";
import type { HadithLanguage } from "@/lib/preferences";

const FIELDS = { ar: "text_ar", en: "text_en", ur: "text_ur" } as const;

/** The text exactly as the API sent it, or null when the dataset has none. */
export const textIn = (hadith: Hadith, language: HadithLanguage): string | null => hadith[FIELDS[language]] || null;

/**
 * The chain of narrators, the quoted words and what follows them. The three parts together are the
 * text, character for character. Without a pair of quotation marks everything counts as the words.
 */
export function splitArabic(text: string): readonly [chain: string, words: string, rest: string] {
  const marks = [...text.matchAll(/["«»]/g)].map(({ index }) => index);
  const [first, last] = [marks[0], marks.at(-1)];
  if (first === undefined || last === undefined || first === last) return ["", text, ""];
  return [text.slice(0, first), text.slice(first, last + 1), text.slice(last + 1)];
}

/**
 * What "Copy hadith" puts on the clipboard: the citation, the complete Arabic, the translation that
 * is being read, then the authenticity with its warnings and grades. When that translation is
 * missing, the other one is copied.
 */
export function copyText(hadith: Hadith, language: "en" | "ur", authenticity: string): string {
  const translation = textIn(hadith, language) ?? textIn(hadith, language === "en" ? "ur" : "en");
  const grades = hadith.grades.map(({ scholar, grade }) => `${scholar}: ${grade}`).join("; ");
  const facts = [authenticity, ...hadith.notices, grades].filter((line) => line !== "").join("\n");
  return [hadith.citation, textIn(hadith, "ar"), translation, facts].filter((part) => part !== null).join("\n\n");
}
