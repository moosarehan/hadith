"use client";

import { ChevronDown, Info } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { Authenticity, useAuthenticityLabel } from "@/components/hadith/Authenticity";
import { Citation } from "@/components/imported/citation";
import { Button } from "@/components/ui/button";
import type { Answer, Hadith } from "@/lib/api/types";
import { detectLanguage } from "@/lib/i18n/script";
import { cn } from "@/lib/utils";

export type OpenSource = (hadithId: string, origin: DOMRect) => void;

const SOUND: readonly string[] = ["sahih_by_collection", "sahih", "hasan"];

/** Text from the backend, shown as plain text in its own direction and typeface. */
export function BackendText({ text, className }: { text: string; className?: string }) {
  return (
    <p dir="auto" lang={detectLanguage(text)} className={cn("reading whitespace-pre-wrap", className)}>
      {text}
    </p>
  );
}

const HEADINGS = { evidence_only: "evidenceOnly", not_found: "notFound", needs_clarification: "clarify", general: "general" } as const;

export function AnswerView({
  answer,
  activeHadith,
  onOpen,
  announced = false,
}: {
  answer: Answer;
  activeHadith: string | null;
  onOpen: OpenSource;
  /** The status line above already says that nothing was found. */
  announced?: boolean;
}) {
  const t = useTranslations("answer");
  const label = useAuthenticityLabel();
  const byId = new Map(answer.hadiths.map((hadith) => [hadith.hadith_id, hadith]));
  const statements = answer.answer.filter(({ text }) => text.trim() !== "");
  // The backend may send the same sentence as its answer and as a notice. It is shown once.
  const spoken = new Set(statements.map(({ text }) => text));
  const notices = [...new Set(answer.notices)].filter((notice) => !spoken.has(notice));
  // With evidence only, the backend's notice says the same as the heading would.
  const silent = answer.status === "answered" || (answer.status === "evidence_only" && notices.length > 0) || (announced && answer.status === "not_found");
  const heading = silent ? null : t(HEADINGS[answer.status as keyof typeof HEADINGS]);
  // A hadith that no sentence rests on is not a source of the answer.
  const cited = new Set(statements.flatMap(({ citations }) => citations));
  const used = answer.hadiths.filter(({ hadith_id }) => cited.has(hadith_id));
  const unused = answer.hadiths.filter(({ hadith_id }) => !cited.has(hadith_id));
  // Without an explanation the first hadiths are the answer itself and stand open.
  const found = used.length === 0 ? unused : [];
  const others = [...(used.length === 0 ? [] : unused), ...answer.more_hadiths];
  const isNote = answer.status === "general";

  return (
    <div data-answer-status={answer.status} className="grid gap-4">
      {heading && !isNote ? <p className="text-xl font-semibold lang-en:leading-snug">{heading}</p> : null}
      {statements.map(({ text, citations }, index) => {
        const sources = citations.map((id) => byId.get(id)).filter((hadith) => hadith !== undefined);
        return (
          <div key={index}>
            <BackendText text={text} />
            {sources.length > 0 ? (
              <div className="flex flex-wrap gap-x-2">
                {sources.map((hadith) => (
                  <Citation
                    key={hadith.hadith_id}
                    label={hadith.citation}
                    name={t("citationLink", { citation: hadith.citation, authenticity: label(hadith) })}
                    warn={!SOUND.includes(hadith.authenticity)}
                    active={hadith.hadith_id === activeHadith}
                    onSelect={(origin) => onOpen(hadith.hadith_id, origin)}
                    card={<CitationCard hadith={hadith} />}
                  />
                ))}
              </div>
            ) : null}
          </div>
        );
      })}
      {isNote ? <Notice text={heading ?? ""} /> : null}
      {notices.map((notice) => (
        <Notice key={notice} text={notice} lang={detectLanguage(notice)} />
      ))}
      {answer.status === "not_found" ? <p className="text-muted">{t("notFoundHelp")}</p> : null}
      {used.length > 0 ? <SourceList title={t("sourcesUsed")} hadiths={used} activeHadith={activeHadith} onOpen={onOpen} /> : null}
      {found.length > 0 ? <SourceList title={t("found")} hadiths={found} activeHadith={activeHadith} onOpen={onOpen} /> : null}
      {others.length > 0 ? <MoreSources hadiths={others} activeHadith={activeHadith} onOpen={onOpen} /> : null}
    </div>
  );
}

/** The hadiths arrive before the explanation does. They can be read at once. */
export function FoundSources({
  hadiths,
  notices,
  running,
  activeHadith,
  onOpen,
}: {
  hadiths: readonly Hadith[];
  notices: readonly string[];
  running: boolean;
  activeHadith: string | null;
  onOpen: OpenSource;
}) {
  const t = useTranslations("answer");
  if (hadiths.length === 0) return null;
  return (
    <div data-found className="grid gap-4">
      {[...new Set(notices)].map((notice) => (
        <Notice key={notice} text={notice} lang={detectLanguage(notice)} />
      ))}
      <SourceList title={t(running ? "foundWaiting" : "found")} hadiths={hadiths} activeHadith={activeHadith} onOpen={onOpen} />
    </div>
  );
}

function CitationCard({ hadith }: { hadith: Hadith }) {
  return (
    <>
      <span lang="en" dir="ltr" className="block text-lg leading-snug font-semibold">
        {hadith.citation}
      </span>
      <Authenticity as="span" hadith={hadith} className="mt-1" />
    </>
  );
}

function Notice({ text, lang }: { text: string; lang?: string }) {
  return (
    <p dir="auto" lang={lang} className="flex items-start gap-2 rounded-card bg-sunk px-4 py-3 [&_svg]:mt-[calc((1lh-1.15em)/2)] [&_svg]:size-[1.15em] [&_svg]:shrink-0 [&_svg]:text-link">
      <Info aria-hidden />
      <span>{text}</span>
    </p>
  );
}

/** Hadiths on the same subject that the answer does not rest on. They wait behind a button. */
function MoreSources({ hadiths, activeHadith, onOpen }: { hadiths: readonly Hadith[]; activeHadith: string | null; onOpen: OpenSource }) {
  const t = useTranslations("answer");
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="grid justify-items-start gap-2">
      <Button variant="outline" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        {t(open ? "hideMore" : "showMore", { count: hadiths.length })}
        <ChevronDown aria-hidden className={cn("transition-transform", open && "rotate-180")} />
      </Button>
      <div id={id} hidden={!open} className="w-full">
        {open ? <SourceList title={t("sourcesOther")} hadiths={hadiths} activeHadith={activeHadith} onOpen={onOpen} /> : null}
      </div>
    </div>
  );
}

/** Every hadith behind the answer with its authenticity, so no warning waits behind a click. */
function SourceList({
  title,
  hadiths,
  activeHadith,
  onOpen,
}: {
  title: string;
  hadiths: readonly Hadith[];
  activeHadith: string | null;
  onOpen: OpenSource;
}) {
  const t = useTranslations("answer");
  const label = useAuthenticityLabel();
  const id = useId();
  return (
    <div className="grid gap-2 pt-1">
      <h3 id={id} className="text-sm font-semibold text-muted">
        {title}
      </h3>
      <ul aria-labelledby={id} className="panel overflow-hidden">
        {hadiths.map((hadith) => (
          <li key={hadith.hadith_id} className="border-b border-rule last:border-b-0">
            <button
              type="button"
              aria-label={t("citationLink", { citation: hadith.citation, authenticity: label(hadith) })}
              aria-pressed={hadith.hadith_id === activeHadith}
              onClick={(event) => onOpen(hadith.hadith_id, event.currentTarget.getBoundingClientRect())}
              className="group flex min-h-12 w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2 text-start transition-colors hover:bg-sunk aria-pressed:bg-highlight"
            >
              <span lang="en" dir="ltr" className={cn("font-semibold text-link underline-offset-4 group-hover:underline", hadith.hadith_id === activeHadith && "underline")}>
                {hadith.citation}
              </span>{" "}
              <Authenticity as="span" hadith={hadith} className="text-base" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
