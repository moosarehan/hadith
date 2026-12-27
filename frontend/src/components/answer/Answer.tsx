"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";

import { Head, QuestionTitle } from "@/components/answer/Head";
import { Threads, type Thread } from "@/components/answer/Threads";
import { Apparatus, HadithBody } from "@/components/hadith/Hadith";
import { useReducedMotion } from "@/components/layout/Preferences";
import type { Answer } from "@/lib/api/types";
import { MADE_WITHOUT_ANSWER } from "@/lib/chat/streams";
import { cleanQuestion, MAX_QUESTION } from "@/lib/chat/question";
import { rowsOf, type Row } from "@/lib/chat/rows";
import { detectLanguage } from "@/lib/i18n/script";

/** Text from the backend, shown as plain text in its own direction and typeface. */
export function BackendText({ text, className }: { text: string; className?: string }) {
  return (
    <p dir="auto" lang={detectLanguage(text)} className={className}>
      {text}
    </p>
  );
}

const place = (values: Record<string, number>) => values as CSSProperties;

interface AnswerProps {
  question: string;
  answer: Answer;
  /** One question on its own page, or one leaf among several. */
  alone: boolean;
  /** The last question can be answered in its own place. */
  onAsk?: ((question: string) => void) | undefined;
  /** False while the page is still covered by the book. */
  seen: boolean;
}

export function AnswerLeaf(props: AnswerProps) {
  switch (props.answer.status) {
    case "general":
      return <General {...props} />;
    case "not_found":
      return <NotFound {...props} />;
    case "needs_clarification":
      return <Clarification {...props} />;
    default:
      return <Page {...props} />;
  }
}

/** Hadiths in the centre column, explanations in the margin, authenticity on the other side. */
function Page({ question, answer, alone, seen }: AnswerProps) {
  const t = useTranslations();
  const calm = useReducedMotion();
  const [more, setMore] = useState(false);
  const [hot, setHot] = useState<{ note?: number; row?: number } | null>(null);
  const { rows, loose } = useMemo(() => rowsOf(answer), [answer]);
  const threads = useMemo(
    () => rows.flatMap(({ notes }) => notes.flatMap((note, position) => note.rows.map((row, step): Thread => ({ note: note.index, row, straight: !alone && step === 0 && position === 0 })))),
    [rows, alone],
  );
  const evidence = answer.status === "evidence_only";
  const spoken = new Set(answer.answer.map(({ text }) => text));
  const notices = [...new Set(answer.notices)].filter((notice) => !spoken.has(notice));
  // With hadiths only, the backend's first notice says why. Its words take the place of ours.
  const [reason, ...others] = evidence ? notices : [undefined, ...notices];
  const shown: readonly Row[] = more ? [...rows, ...answer.more_hadiths.map((hadith) => ({ hadith, notes: [], cited: false }))] : rows;
  const calmScroll = calm ? "auto" : "smooth";
  const closing = others.length > 0 || loose.length > 0 || alone || answer.more_hadiths.length > 0;

  return (
    <article data-turn data-answer-status={answer.status} className={alone ? "leafgrid alone" : "leafgrid turn"} style={place({ "--n": shown.length })}>
      <div className="frame" />
      <Head question={question}>
        {evidence ? reason === undefined ? t("book.evidence", { count: rows.length }) : <bdi lang={detectLanguage(reason)}>{reason}</bdi> : t("book.fits", { count: rows.length })}
      </Head>
      {shown.map(({ hadith, notes, cited }, row) => (
        <div key={hadith.hadith_id} className={row === shown.length - 1 ? "item last" : "item"} data-row={row} style={place({ "--i": row })}>
          {notes.length > 0 ? (
            <div className={alone ? "note" : "note lined"} lang={detectLanguage(notes[0]?.text ?? "")}>
              {notes.map(({ index, text }) => (
                <button
                  key={index}
                  type="button"
                  data-note={index}
                  lang={detectLanguage(text)}
                  dir="auto"
                  aria-describedby={`hadith-${answer.message_id}-${row}`}
                  onMouseEnter={() => setHot({ note: index })}
                  onMouseLeave={() => setHot(null)}
                  onFocus={() => setHot({ note: index })}
                  onBlur={() => setHot(null)}
                  onClick={(event) => event.currentTarget.closest("[data-row]")?.querySelector(".had")?.scrollIntoView({ behavior: calmScroll, block: "center" })}
                >
                  {text}
                </button>
              ))}
            </div>
          ) : null}
          <HadithBody id={`hadith-${answer.message_id}-${row}`} hadith={hadith} mark={cited ? "done" : "empty"} onHover={(on) => setHot(on ? { row } : null)} />
          <Apparatus hadith={hadith} mark={cited ? "done" : "empty"} last={row === shown.length - 1} />
        </div>
      ))}
      {closing ? (
        <div className="made">
          {loose.map((text) => (
            <BackendText key={text} text={text} />
          ))}
          {others.map((notice) => (notice === undefined ? null : <BackendText key={notice} text={notice} />))}
          {answer.more_hadiths.length > 0 ? (
            <button type="button" className="link" aria-expanded={more} onClick={() => setMore(!more)}>
              {more ? t("answer.hideMore") : t("answer.showMore", { count: answer.more_hadiths.length })}
            </button>
          ) : null}
          {alone && !evidence ? <p>{t("book.made")}</p> : null}
        </div>
      ) : null}
      <Threads threads={threads} hot={hot} seen={seen} />
    </article>
  );
}

/** The paper is left uncombed: there is nothing to stand on it. */
function NotFound({ question, answer, onAsk }: AnswerProps) {
  const t = useTranslations("book");
  const said = answer.answer[0]?.text ?? answer.notices[0];
  return (
    <article data-turn data-answer-status={answer.status} className="leafgrid turn">
      <Head question={question} made={MADE_WITHOUT_ANSWER}>
        {said ? <bdi lang={detectLanguage(said)}>{said}</bdi> : t("notFound")}
      </Head>
      <div className="under">
        <p className="say">
          {t.rich("tryOther", {
            link: (words: ReactNode) =>
              onAsk ? (
                <button type="button" className="link" onClick={() => onAsk(t("exampleReference"))}>
                  {words}
                </button>
              ) : (
                words
              ),
          })}
        </p>
      </div>
    </article>
  );
}

function Clarification({ question, answer, onAsk }: AnswerProps) {
  const t = useTranslations("book");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reply = cleanQuestion(String(new FormData(event.currentTarget).get("reply") ?? ""));
    if (reply !== "") onAsk?.(reply);
  }
  return (
    <article data-turn data-answer-status={answer.status} className="leafgrid turn">
      <Head question={question} made={MADE_WITHOUT_ANSWER}>
        {t("clarify")}
      </Head>
      <div className="under">
        {answer.answer.map(({ text }) => (
          <BackendText key={text} text={text} className="say big" />
        ))}
        {onAsk ? (
          <form className="write" autoComplete="off" onSubmit={submit}>
            <input name="reply" dir="auto" maxLength={MAX_QUESTION} aria-label={t("yourAnswer")} placeholder={t("yourAnswer")} />
            <button type="submit" className="go">
              {t("ask")}
            </button>
          </form>
        ) : null}
      </div>
    </article>
  );
}

/** Small talk and questions about the site: no paper, no frame, no dot. */
function General({ question, answer }: AnswerProps) {
  const t = useTranslations("book");
  const spoken = new Set(answer.answer.map(({ text }) => text));
  return (
    <article data-turn data-answer-status={answer.status} className="leafgrid">
      <div className="under bare">
        <QuestionTitle text={question} className="title" />
        {answer.answer.map(({ text }) => (
          <BackendText key={text} text={text} className="say big" />
        ))}
        {answer.notices.filter((notice) => !spoken.has(notice)).map((notice) => (
          <BackendText key={notice} text={notice} className="aside" />
        ))}
        <p className="aside">{t("general")}</p>
      </div>
    </article>
  );
}
