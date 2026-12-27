import { readFileSync } from "node:fs";

import type { Answer, Hadith } from "@/lib/api/types";

/**
 * The records in design/prototype/sample.js, in the form in which our API sends them. They are only
 * read here, by tests, so that the prototype and the site show the same content.
 */
interface SampleHadith {
  id: string;
  cite: string;
  citeUr: string;
  chapter: string;
  chapterUr: string;
  auth: "collection" | "disputed";
  ar: string;
  en: string;
  ur: string;
  grades: [scholar: string, grade: string][];
  say: string;
  sayUr: string;
}

const source = readFileSync(new URL("../../design/prototype/sample.js", import.meta.url), "utf8");
const list = <T>(name: string) => JSON.parse(source.split(`export const ${name} = `)[1]?.split(/^\];$/m)[0] + "]") as T[];

export const SAMPLES = list<SampleHadith>("HADITHS");
const COUNTS = list<{ id: string; en: string; n: number }>("BOOKS");

export const QUESTION = { en: "Hadith about patience", ur: "صبر کے بارے میں حدیث" } as const;
export type Language = keyof typeof QUESTION;

const gradeClass = (grade: string) => (/daif/i.test(grade) ? "daif" : /hasan/i.test(grade) ? "hasan" : "sahih");

export function record(sample: SampleHadith, language: Language): Hadith {
  const disputed = sample.auth === "disputed";
  return {
    hadith_id: sample.id,
    citation: sample.cite,
    chapter: language === "ur" ? sample.chapterUr : sample.chapter,
    text_ar: sample.ar,
    text_en: sample.en,
    text_ur: sample.ur,
    authenticity: disputed ? "disputed" : "sahih_by_collection",
    authenticity_label: disputed ? "Scholars differ" : "Sahih (by inclusion in the collection)",
    grades: sample.grades.map(([scholar, grade]) => ({ scholar, grade, grade_class: gradeClass(grade) })),
    notices: [],
  };
}

export function answer(status: Answer["status"], parts: Partial<Answer> = {}): Answer {
  return { message_id: crypto.randomUUID(), route: "search", status, answer: [], hadiths: [], more_hadiths: [], notices: [], ...parts };
}

export function patience(language: Language, ids: readonly string[] = SAMPLES.map(({ id }) => id)): Answer {
  const chosen = SAMPLES.filter(({ id }) => ids.includes(id));
  return answer("answered", {
    answer: chosen.map((sample) => ({ text: language === "ur" ? sample.sayUr : sample.say, citations: [sample.id] })),
    hadiths: chosen.map((sample) => record(sample, language)),
  });
}

export const collections = COUNTS.map(({ id, en, n }) => ({ id, name: en, count: n }));
