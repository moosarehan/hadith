"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { BackendText } from "@/components/chat/AnswerView";
import { useMediaQuery } from "@/components/layout/Preferences";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { detectLanguage } from "@/lib/i18n/script";
import { cn } from "@/lib/utils";
import { Star } from "@/scene/fallback/Star";
import { useSceneSlot } from "@/scene/SceneHost";
import type { StarState, StatusText } from "@/scene/starStates";

/** The question at the head of its answer. A very long one is set as ordinary text. */
export function Question({ text }: { text: string }) {
  const t = useTranslations("chat");
  const long = text.length > 180;
  return (
    <h2 dir="auto" lang={detectLanguage(text)} data-question className={cn("whitespace-pre-wrap", long ? "reading font-medium" : "headline text-2xl lang-en:leading-snug")}>
      <span className="sr-only">{t("youAsked")}: </span>
      {text}
    </h2>
  );
}

/** How far the backend has come, taken only from what it reported. */
const PROGRESS: Partial<Record<StatusText, number>> = { reading: 0, unknown: 0, searching: 1, checking: 2, writing: 3, verifying: 4, answering: 4, done: 4 };
const SEGMENTS = [1, 2, 3, 4] as const;

/**
 * The working star and what the backend is doing, in words. The words are announced politely. It
 * stands between a question and its answer, so nothing is pushed around while the answer grows, and
 * it stays there with the result. On a wide screen the 3D star takes the place of the drawn one.
 * `children` takes the place of the words when something failed.
 */
export function StatusLine({
  star,
  text,
  children,
}: {
  star: StarState;
  text: StatusText | null;
  children?: ReactNode;
}) {
  const t = useTranslations("status");
  const running = text !== null && text !== "done" && text !== "notFound";
  const visible = text !== null || Boolean(children);
  const wide = useMediaQuery("(min-width: 64rem)");
  const [place, setPlace] = useState<HTMLSpanElement | null>(null);
  const live = useSceneSlot("status", place, "working", { enabled: wide && text !== null });
  const progress = text === null ? undefined : PROGRESS[text];
  return (
    <div
      className={cn(
        // The height leaves room for the longest words, so the answer below does not move with them.
        visible ? "panel flex min-h-24 items-center gap-4 px-4 py-3" : "sr-only",
        running && "sticky top-2 z-[2]",
      )}
    >
      {visible ? (
        <span ref={setPlace} data-status-star={live ? "3d" : "drawn"} className="relative grid size-16 shrink-0 place-items-center">
          <Star state={star} className={cn("size-13 transition-opacity duration-200", live && "opacity-0")} />
        </span>
      ) : null}
      <div className="grid min-w-0 flex-1 gap-1">
        {/* On a phone both lines keep room for two, so that a longer sentence does not push the draft down. */}
        <p role="status" data-status={text ?? ""} className={cn("text-lg font-semibold", running && "max-sm:flex max-sm:min-h-[2lh] max-sm:items-end")}>
          {text ? t(text) : null}
        </p>
        {running ? <p className="text-muted max-sm:min-h-[2lh]">{t(text === "answering" ? "readAlong" : "usualTime")}</p> : null}
        {progress === undefined ? null : (
          <span aria-hidden data-progress={progress} className="mt-1 grid max-w-xs grid-cols-4 gap-1.5">
            {SEGMENTS.map((segment) => (
              <span key={segment} className="h-1 overflow-hidden rounded-full bg-sunk">
                <span className={cn("block size-full origin-left bg-primary transition-transform duration-300 rtl:origin-right", segment > progress && "scale-x-0")} />
              </span>
            ))}
          </span>
        )}
        {children}
      </div>
    </div>
  );
}

export const hasText = (statements: readonly string[]) => statements.some((text) => text.trim() !== "");

/** The explanation while it arrives. The backend has already checked it against its hadiths. */
export function Draft({ statements }: { statements: readonly string[] }) {
  if (!hasText(statements)) return null;
  return (
    <div data-draft className="grid gap-4">
      {statements.map((text, index) => (text === "" ? null : <BackendText key={index} text={text} />))}
    </div>
  );
}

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

export function Failure({ error, retryAt, onRetry }: { error: ApiError | null; retryAt: number; onRetry: () => void }) {
  const t = useTranslations();
  const seconds = useSecondsUntil(retryAt);
  const kind = errorText(error);
  const message = kind === "rateLimited" && seconds === 0 ? null : t(`errors.${kind}`, { seconds });
  return (
    <div data-failure={kind} className="grid justify-items-start gap-2">
      {/* The countdown is only seen. It is announced once, not every second. */}
      <p role="alert" className="sr-only">
        {t(`errors.${kind}`, { seconds: error?.retryAfter ?? 0 })}
      </p>
      {message ? (
        <p aria-hidden className="border-s-4 border-danger ps-3 text-danger">
          {message}
        </p>
      ) : null}
      <Button variant="outline" disabled={seconds > 0} onClick={onRetry}>
        {t("common.tryAgain")}
      </Button>
    </div>
  );
}

export function Unanswered({ message, onRetry }: { message: string; onRetry: () => void }) {
  const t = useTranslations("chat");
  return (
    <div className="grid justify-items-start gap-2">
      <p className="text-muted">{message}</p>
      <Button variant="outline" onClick={onRetry}>
        {t("askAgain")}
      </Button>
    </div>
  );
}
