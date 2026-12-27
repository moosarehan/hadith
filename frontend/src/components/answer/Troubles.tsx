"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { QuestionTitle } from "@/components/answer/Head";
import type { ApiError } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";

function useSecondsUntil(time: number): number {
  const [now, setNow] = useState(() => Date.now());
  const left = Math.max(0, Math.ceil((time - now) / 1000));
  useEffect(() => {
    if (time <= Date.now()) return;
    const timer = setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= time) clearInterval(timer);
    }, 500);
    return () => clearInterval(timer);
  }, [time]);
  return left;
}

/** No paper and no frame: nothing was answered. The question stands small above what happened. */
function Bare({ question, children, failure, inBook = false }: { question: string; children: ReactNode; failure?: string; inBook?: boolean }) {
  if (inBook) {
    return (
      <div data-failure={failure} className="bare">
        <QuestionTitle text={question} className="case" />
        {children}
      </div>
    );
  }
  return (
    <article data-turn data-failure={failure} className="leafgrid">
      <div className="under bare">
        <QuestionTitle text={question} className="case" />
        {children}
      </div>
    </article>
  );
}

/** The backend gave up, refused, or the connection was lost. `inBook`: it stands on a page of the book. */
export function Failure({ question, error, retryAt, onRetry, inBook }: { question: string; error: ApiError | null; retryAt: number; onRetry: () => void; inBook?: boolean }) {
  const t = useTranslations();
  const seconds = useSecondsUntil(retryAt);
  const kind = errorText(error);
  const plain = kind === "generic" || kind === "dropped";
  const words = (left: number) => (plain ? t("book.failedBody") : t(`errors.${kind}`, { seconds: left }));
  return (
    <Bare question={question} failure={kind} inBook={inBook}>
      <h3>{t("book.failed")}</h3>
      {/* The countdown is only seen. It is announced once, not every second. */}
      <p role="alert" className="sr">
        {t("book.failed")}. {words(error?.retryAfter ?? 0)}
      </p>
      {kind === "rateLimited" && seconds === 0 ? null : (
        <p className="say" aria-hidden="true">
          {words(seconds)}
        </p>
      )}
      <p>
        <button type="button" className="go" disabled={seconds > 0} onClick={onRetry}>
          {t("common.tryAgain")}
        </button>
      </p>
    </Bare>
  );
}

/** The person stopped it, or the page was closed before the answer came. */
export function Unanswered({ question, message, onRetry }: { question: string; message: string; onRetry: () => void }) {
  const t = useTranslations("chat");
  return (
    <Bare question={question} failure="unanswered">
      <h3>{message}</h3>
      <p>
        <button type="button" className="go" onClick={onRetry}>
          {t("askAgain")}
        </button>
      </p>
    </Bare>
  );
}
