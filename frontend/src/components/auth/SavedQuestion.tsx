"use client";

import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

import { keptQuestion } from "@/lib/pendingQuestion";
import { detectLanguage } from "@/lib/i18n/script";

const never = () => () => {};

/** The label on the lining. It is only there when a question waits to be asked. */
export function SavedQuestion() {
  const t = useTranslations("book");
  const question = useSyncExternalStore(never, keptQuestion, () => null);
  if (question === null) return null;
  return (
    <div className="ruled tag">
      <p>{t("saved")}</p>
      <b lang={detectLanguage(question)} dir="auto">
        {question}
      </b>
      <p>{t("savedNote")}</p>
    </div>
  );
}
