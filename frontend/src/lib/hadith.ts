import type { Hadith } from "@/lib/api/types";
import type { HadithLanguage } from "@/lib/preferences";

const FIELDS = { ar: "text_ar", en: "text_en", ur: "text_ur" } as const;

export const HADITH_LANGUAGES = ["ar", "en", "ur"] as const satisfies readonly HadithLanguage[];

/** The text exactly as the API sent it, or null when the dataset has none. */
export const textIn = (hadith: Hadith, language: HadithLanguage): string | null => hadith[FIELDS[language]] || null;

export interface CopyLabels {
  authenticity: string;
  authenticityLabel: string;
  grades: string;
}

/**
 * What "Copy" puts on the clipboard: the complete text, then its citation, authenticity, warnings
 * and grades. When the chosen language is missing, every language that exists is copied.
 */
export function copyText(hadith: Hadith, language: HadithLanguage, labels: CopyLabels): string {
  const chosen = textIn(hadith, language);
  const texts = chosen ? [chosen] : HADITH_LANGUAGES.map((code) => textIn(hadith, code)).filter((text) => text !== null);
  const facts = [hadith.citation, `${labels.authenticityLabel}: ${labels.authenticity}`, ...hadith.notices];
  if (hadith.grades.length > 0) {
    facts.push(`${labels.grades}: ${hadith.grades.map(({ scholar, grade }) => `${scholar}: ${grade}`).join("; ")}`);
  }
  return [...texts, facts.join("\n")].join("\n\n");
}
