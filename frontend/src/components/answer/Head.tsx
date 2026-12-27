"use client";

import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { LiveMarble, Marble } from "@/components/paper/Marble";
import { detectLanguage } from "@/lib/i18n/script";
import { paperFor } from "@/scene/papers";

/** The question at the head of its answer. A very long one is set as ordinary text. */
export function QuestionTitle({ text, className }: { text: string; className?: string }) {
  const t = useTranslations("book");
  const locale = useLocale();
  // With a direction of its own, the hidden part does not decide the direction of the question.
  return (
    <h2 data-question dir="auto" lang={detectLanguage(text)} className={[className, text.length > 180 ? "long" : ""].filter(Boolean).join(" ") || undefined}>
      <span className="sr" lang={locale} dir={locale === "ur" ? "rtl" : "ltr"}>
        {`${t("youAsked")}: `}
      </span>
      {text}
    </h2>
  );
}

/** A band of the question's own marbled paper with the title label pasted on it. */
export function Head({ question, made = 1, live = false, children }: { question: string; made?: number; live?: boolean; children: ReactNode }) {
  const Paper = live ? LiveMarble : Marble;
  return (
    <div className="head">
      <Paper recipe={paperFor(question)} w={1400} h={700} zoom={0.62} made={made} />
      <div className="label ruled">
        <QuestionTitle text={question} />
        <p>{children}</p>
      </div>
    </div>
  );
}
