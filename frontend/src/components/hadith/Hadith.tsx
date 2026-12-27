"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { tell } from "@/components/book/store";
import { Square } from "@/components/hadith/Square";
import { gradeShape, shapeOf, useAuthenticity, useCitation, useTranslationLanguage } from "@/components/hadith/useHadithWords";
import { Mark } from "@/components/paper/Mark";
import type { Hadith } from "@/lib/api/types";
import { hadithPath } from "@/lib/collections";
import { copyText, splitArabic, textIn } from "@/lib/hadith";
import { detectLanguage } from "@/lib/i18n/script";

/** The complete Arabic. The chain is set in softer ink and the quoted words in full ink. */
function Arabic({ text }: { text: string }) {
  const [chain, words, rest] = splitArabic(text);
  return (
    <p className="ar" lang="ar" dir="rtl" data-hadith-text="ar">
      {chain}
      <b className={chain === "" && rest === "" ? "whole" : undefined}>{words}</b>
      {rest}
    </p>
  );
}

const MISSING = { ar: "missingArabic", en: "missingEnglish", ur: "missingUrdu" } as const;

function Missing({ language }: { language: "ar" | "en" | "ur" }) {
  return (
    <p className="tr none" data-missing-text={language}>
      {useTranslations("hadith")(MISSING[language])}
    </p>
  );
}

/** A fabricated or weak hadith says so in a band above it, before anybody reads the text. */
function Warning({ hadith }: { hadith: Hadith }) {
  const t = useTranslations("book");
  if (hadith.authenticity === "mawdu") {
    return (
      <p className="warn" data-warning="mawdu">
        {t("mawduWarning")}
      </p>
    );
  }
  if (hadith.authenticity !== "daif") return null;
  const by = hadith.grades.find(({ grade_class }) => grade_class.endsWith("daif"));
  return (
    <p className="warn quiet" data-warning="daif">
      <Square shape="none" />
      <span>{by ? t.rich("daifBy", { scholar: by.scholar, name: (words) => <bdi>{words}</bdi> }) : t("daif")}</span>
    </p>
  );
}

/** One hadith in full. `mark` is the scribes' circle below it. */
export function HadithBody({
  hadith,
  mark,
  id,
  heading: Heading = "h3",
  link = true,
  tools,
  onHover,
}: {
  hadith: Hadith;
  mark: "done" | "empty";
  id?: string;
  heading?: "h2" | "h3";
  link?: boolean;
  /** Stands between the Arabic and the translation. */
  tools?: ReactNode;
  onHover?: (on: boolean) => void;
}) {
  const cite = useCitation();
  const language = useTranslationLanguage();
  const path = link ? hadithPath(hadith.citation) : null;
  const [arabic, translation] = [textIn(hadith, "ar"), textIn(hadith, language)];
  const citation = <bdi>{cite(hadith.citation)}</bdi>;
  const boxed = hadith.authenticity === "mawdu" || hadith.authenticity === "daif";
  const body = (
    <>
      <Warning hadith={hadith} />
      <Heading className="cite">
        {path ? (
          <Link href={path} prefetch={false}>
            {citation}
          </Link>
        ) : (
          citation
        )}
      </Heading>
      {hadith.chapter ? (
        <p className="ch" lang={detectLanguage(hadith.chapter)}>
          <bdi>{hadith.chapter}</bdi>
        </p>
      ) : null}
      {arabic === null ? <Missing language="ar" /> : <Arabic text={arabic} />}
      {tools}
      {translation === null ? (
        <Missing language={language} />
      ) : (
        <p className="tr" lang={language} dir={language === "ur" ? "rtl" : "ltr"} data-hadith-text={language}>
          {translation}
        </p>
      )}
      {hadith.notices.map((notice) => (
        <p key={notice} className="aside" lang={detectLanguage(notice)} dir="auto">
          {notice}
        </p>
      ))}
    </>
  );
  return (
    <section className="had" id={id} data-citation={hadith.citation} aria-label={hadith.citation} onMouseEnter={() => onHover?.(true)} onMouseLeave={() => onHover?.(false)}>
      {boxed ? <div className="boxed">{body}</div> : body}
      <div className="stop">
        <Mark done={mark === "done"} />
      </div>
    </section>
  );
}

/** The right column: how authentic it is, who says so, and the button that copies it. */
export function Apparatus({ hadith, mark, last }: { hadith: Hadith; mark: "done" | "empty"; last: boolean }) {
  const t = useTranslations("book");
  const authenticity = useAuthenticity()(hadith);
  const language = useTranslationLanguage();
  const shape = shapeOf(hadith.authenticity);

  async function copy() {
    try {
      await navigator.clipboard.writeText(copyText(hadith, language, authenticity.full));
      tell(t("copied"));
    } catch {
      tell(t("copyFailed"));
    }
  }

  return (
    <div className="app">
      <strong data-authenticity={hadith.authenticity}>
        {shape ? <Square shape={shape} /> : null}
        {authenticity.label}
      </strong>
      {authenticity.note ? <span>{authenticity.note}</span> : null}
      {hadith.grades.length > 0 ? (
        <dl>
          {hadith.grades.map(({ scholar, grade, grade_class }, index) => (
            <Grade key={index} scholar={scholar} grade={grade} shape={gradeShape(grade_class)} />
          ))}
        </dl>
      ) : null}
      <button type="button" className="link" aria-label={`${t("copy")}, ${hadith.citation}`} onClick={() => void copy()}>
        {t("copy")}
      </button>
      <div className={last ? "endmark last" : "endmark"}>
        <Mark done={mark === "done"} />
      </div>
    </div>
  );
}

function Grade({ scholar, grade, shape }: { scholar: string; grade: string; shape: ReturnType<typeof gradeShape> }) {
  return (
    <>
      <Square shape={shape} />
      <dt>
        <bdi>{scholar}</bdi>
      </dt>
      <dd>
        <bdi>{grade}</bdi>
      </dd>
    </>
  );
}
