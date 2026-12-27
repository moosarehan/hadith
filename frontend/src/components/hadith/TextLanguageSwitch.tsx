"use client";

import { useTranslations } from "next-intl";

import { usePreferences, useReducedMotion } from "@/components/layout/Preferences";
import { SegmentedControl } from "@/components/imported/segmented-control";

export function TextLanguageSwitch({ className }: { className?: string }) {
  const t = useTranslations("hadith");
  const { textLanguage, setTextLanguage } = usePreferences();
  return (
    <SegmentedControl
      className={className}
      label={t("textLanguage")}
      value={textLanguage}
      onChange={setTextLanguage}
      reducedMotion={useReducedMotion()}
      options={[
        { value: "ar", label: t("arabic") },
        { value: "en", label: t("english") },
        { value: "ur", label: t("urdu") },
      ]}
    />
  );
}
