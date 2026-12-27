import { useLocale, useTranslations } from "next-intl";

import { usePreferences } from "@/components/layout/Preferences";
import type { Shape } from "@/components/hadith/Square";
import type { Hadith } from "@/lib/api/types";
import { COLLECTIONS } from "@/lib/collections";

type Graded = Pick<Hadith, "authenticity" | "authenticity_label" | "grades">;

/** Which square belongs to an authenticity. A dispute has none, because every scholar gets one. */
const SHAPES: Record<string, Shape | null> = {
  sahih_by_collection: "full",
  sahih: "full",
  hasan: "half",
  daif: "none",
  disputed: null,
  mawdu: "no",
  ungraded: "dashed",
};

export const shapeOf = (authenticity: string): Shape | null => (Object.hasOwn(SHAPES, authenticity) ? (SHAPES[authenticity] ?? null) : "dashed");

const GRADES: Record<string, Shape> = { sahih: "full", hasan: "half", daif: "none", very_daif: "none", mawdu: "no" };
export const gradeShape = (grade: string): Shape => (Object.hasOwn(GRADES, grade) ? (GRADES[grade] ?? "dashed") : "dashed");

/** The label in the reader's language. A level this page does not know keeps the backend's label. */
export function useAuthenticity(): (hadith: Graded) => { label: string; full: string; note: string | null } {
  const t = useTranslations("book");
  return ({ authenticity, authenticity_label }) => {
    switch (authenticity) {
      case "sahih_by_collection":
        return { label: t("sahih"), full: t("labelByCollection"), note: t("byInclusion") };
      case "disputed":
        return { label: t("differ"), full: t("differ"), note: null };
      case "mawdu":
        return { label: t("mawdu"), full: t("mawduWarning"), note: null };
      case "sahih":
      case "hasan":
      case "daif":
      case "ungraded":
        return { label: t(authenticity), full: t(authenticity), note: null };
      default:
        return { label: authenticity_label, full: authenticity_label, note: null };
    }
  };
}

/** A citation with the collection's name in the reader's language. The number is never touched. */
export function useCitation(): (citation: string) => string {
  const t = useTranslations("collections.names");
  return (citation) => {
    const collection = COLLECTIONS.find(({ name }) => citation.startsWith(`${name} `));
    return collection ? t(collection.id) + citation.slice(collection.name.length) : citation;
  };
}

/** The language translations are read in. Arabic always stands above it. */
export function useTranslationLanguage(): "en" | "ur" {
  const locale = useLocale();
  const { textLanguage } = usePreferences();
  return textLanguage === "ar" ? (locale === "ur" ? "ur" : "en") : textLanguage;
}
