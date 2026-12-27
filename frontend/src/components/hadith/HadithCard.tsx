"use client";

import { BookOpenText, Check, Copy, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useState, type Ref } from "react";

import { Authenticity, useAuthenticityLabel } from "@/components/hadith/Authenticity";
import { HadithText } from "@/components/hadith/HadithText";
import { IconSwap } from "@/components/imported/button-copy";
import { usePreferences } from "@/components/layout/Preferences";
import { Button } from "@/components/ui/button";
import type { Hadith } from "@/lib/api/types";
import { hadithPath } from "@/lib/collections";
import { copyText } from "@/lib/hadith";
import { detectLanguage } from "@/lib/i18n/script";
import { cn } from "@/lib/utils";

export function HadithCard({
  hadith,
  foldable = false,
  linkToPage = true,
  highlighted = false,
  headingLevel: Heading = "h3",
  className,
  ref,
}: {
  hadith: Hadith;
  foldable?: boolean;
  linkToPage?: boolean;
  highlighted?: boolean;
  headingLevel?: "h1" | "h2" | "h3";
  className?: string;
  ref?: Ref<HTMLElement>;
}) {
  const t = useTranslations("hadith");
  const { textLanguage } = usePreferences();
  const path = linkToPage ? hadithPath(hadith.citation) : null;
  return (
    <article
      ref={ref}
      tabIndex={-1}
      data-citation={hadith.citation}
      data-highlighted={highlighted || undefined}
      aria-label={hadith.citation}
      className={cn("grid gap-3 outline-offset-4", className)}
    >
      <Heading lang="en" dir="ltr" className={cn("leading-snug font-bold tracking-tight rtl:text-right", Heading === "h1" ? "text-3xl" : "text-xl")}>
        {hadith.citation}
      </Heading>
      <Authenticity hadith={hadith} />
      {hadith.notices.map((notice) => (
        <p key={notice} lang={detectLanguage(notice)} dir="auto" className="rounded-lg bg-caution-soft px-3 py-2 text-caution">
          {notice}
        </p>
      ))}
      <HadithText hadith={hadith} language={textLanguage} foldable={foldable} />
      {hadith.chapter ? (
        <p className="text-muted">
          {t("chapter")}: <bdi lang={detectLanguage(hadith.chapter)}>{hadith.chapter}</bdi>
        </p>
      ) : null}
      <Grades hadith={hadith} />
      <div className="-mx-2 -mb-2 flex flex-wrap border-t border-rule pt-2">
        <CopyButton hadith={hadith} />
        {path ? (
          <Button asChild variant="quiet">
            <Link href={path} aria-label={t("openPageLabel", { citation: hadith.citation })}>
              <BookOpenText aria-hidden />
              {t("openPage")}
            </Link>
          </Button>
        ) : null}
      </div>
    </article>
  );
}

function Grades({ hadith }: { hadith: Hadith }) {
  const t = useTranslations("hadith");
  if (hadith.grades.length === 0) return <p className="text-muted">{t("gradesNone")}</p>;
  return (
    <div>
      <p className="text-sm font-semibold text-muted">{t("grades")}</p>
      <dl className="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-4">
        {hadith.grades.map(({ scholar, grade }, index) => (
          <div key={`${scholar}-${index}`} className="col-span-2 grid grid-cols-subgrid border-t border-rule py-1 first:border-t-0">
            <dt className="text-muted">
              <bdi>{scholar}</bdi>
            </dt>
            <dd>
              <bdi>{grade}</bdi>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function CopyButton({ hadith }: { hadith: Hadith }) {
  const t = useTranslations("hadith");
  const authenticity = useAuthenticityLabel()(hadith);
  const { textLanguage } = usePreferences();
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (state !== "copied") return;
    const timer = setTimeout(() => setState("idle"), 2500);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(
        copyText(hadith, textLanguage, {
          authenticity,
          authenticityLabel: t("copyAuthenticity"),
          grades: t("copyGrades"),
        }),
      );
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  return (
    <>
      <Button variant="quiet" onClick={copy} aria-label={t("copyLabel", { citation: hadith.citation })}>
        <IconSwap id={state}>{state === "copied" ? <Check aria-hidden /> : state === "failed" ? <RotateCcw aria-hidden /> : <Copy aria-hidden />}</IconSwap>
        {t("copy")}
      </Button>
      <span role="status" className="self-center text-muted">
        {state === "copied" ? t("copied") : state === "failed" ? t("copyFailed") : null}
      </span>
    </>
  );
}
