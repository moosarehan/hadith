"use client";

import { useTranslations } from "next-intl";
import { useLayoutEffect, useRef, useState } from "react";

import { textIn } from "@/lib/hadith";
import { Button } from "@/components/ui/button";
import type { Hadith } from "@/lib/api/types";
import type { HadithLanguage } from "@/lib/preferences";
import { cn } from "@/lib/utils";

/** A text may fold only when it is longer than this many lines on the reader's screen. */
export const FOLD_AFTER_LINES = 20;

const MISSING = { ar: "missingArabic", en: "missingEnglish", ur: "missingUrdu" } as const;

export function HadithText({ hadith, language, foldable = false }: { hadith: Hadith; language: HadithLanguage; foldable?: boolean }) {
  const t = useTranslations("hadith");
  const text = textIn(hadith, language);
  if (text === null) {
    return (
      <p data-missing-text={language} className="text-muted">
        {t(MISSING[language])}
      </p>
    );
  }
  // The key starts a new text unfolded or folded on its own, whatever the last one was.
  return <FoldableText key={`${hadith.hadith_id}-${language}`} text={text} language={language} foldable={foldable} />;
}

function FoldableText({ text, language, foldable }: { text: string; language: HadithLanguage; foldable: boolean }) {
  const t = useTranslations("hadith");
  const ref = useRef<HTMLParagraphElement>(null);
  const [isLong, setIsLong] = useState(false);
  const [showAll, setShowAll] = useState(false);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!foldable || !element) return;
    const measure = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(element).lineHeight);
      // Folding away only a few lines would hide text for nothing.
      setIsLong(element.scrollHeight > lineHeight * (FOLD_AFTER_LINES + 4));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [foldable]);

  const folded = foldable && isLong && !showAll;
  return (
    <div>
      <p
        ref={ref}
        data-hadith-text={language}
        lang={language}
        dir={language === "en" ? "ltr" : "rtl"}
        className={cn("reading whitespace-pre-wrap", folded && "overflow-hidden")}
        style={folded ? { maxHeight: `${FOLD_AFTER_LINES}lh` } : undefined}
      >
        {text}
      </p>
      {folded ? (
        <p className="mt-2 flex flex-wrap items-center gap-x-2 border-t border-rule pt-2">
          <span>{t("continues")}</span>
          <Button variant="link" onClick={() => setShowAll(true)}>
            {t("showAll")}
          </Button>
        </p>
      ) : null}
    </div>
  );
}
