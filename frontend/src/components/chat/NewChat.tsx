"use client";

import { ArrowUpRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useEffect } from "react";

import { QuestionBar } from "@/components/chat/QuestionBar";
import { Failure, Question, StatusLine } from "@/components/chat/StreamParts";
import { useStartConversation } from "@/components/chat/useConversationActions";
import { ApiError } from "@/lib/api/client";
import { detectLanguage } from "@/lib/i18n/script";
import { takeQuestion } from "@/lib/pendingQuestion";
import { Mosaic } from "@/scene/fallback/Mosaic";

const EXAMPLES = ["exampleOne", "exampleTwo", "exampleThree", "exampleFour"] as const;

export function NewChat() {
  const t = useTranslations("chat");
  const router = useRouter();
  const { mutate, isPending, isSuccess, error, variables, reset } = useStartConversation();
  const starting = isPending || isSuccess;

  const start = useCallback(
    (question: string) => mutate(question, { onSuccess: ({ id }) => router.push(`/chat/${id}`) }),
    [mutate, router],
  );

  // The question from the start page, or the one that was kept while signing in. It is asked once.
  useEffect(() => {
    const waiting = takeQuestion();
    if (waiting) start(waiting);
  }, [start]);

  const failure = error instanceof ApiError ? error : error ? new ApiError(0, "error") : null;
  return (
    <main id="content" tabIndex={-1} className="flex min-h-0 flex-1 scroll-pb-40 flex-col overflow-y-auto outline-none">
      {starting || failure ? (
        <div className="mx-auto grid w-full max-w-[44rem] flex-1 content-start gap-5 px-4 py-6 sm:px-6 lg:py-10">
          <Question text={variables ?? ""} />
          {failure ? (
            <Failure
              error={failure}
              retryAt={failure.retryAfter ? failure.raisedAt + failure.retryAfter * 1000 : 0}
              onRetry={() => {
                reset();
                start(variables ?? "");
              }}
            />
          ) : (
            <StatusLine star="rest" text="unknown" />
          )}
        </div>
      ) : (
        <div className="mx-auto grid w-full max-w-[44rem] flex-1 content-center gap-6 px-4 py-8 sm:px-6">
          <Mosaic className="size-24 [@media(max-height:36rem)]:hidden" />
          <h1 className="headline text-3xl sm:text-4xl">{t("emptyTitle")}</h1>
          <ul aria-label={t("examplesLabel")} className="panel divide-y divide-rule overflow-hidden">
            {EXAMPLES.map((key) => {
              const example = t(key);
              return (
                <li key={key}>
                  <button
                    type="button"
                    onClick={() => start(example)}
                    className="group flex min-h-14 w-full items-center justify-between gap-3 px-4 py-2 text-start transition-colors hover:bg-sunk"
                  >
                    <span lang={detectLanguage(example)} dir="auto">
                      {example}
                    </span>
                    <ArrowUpRight
                      aria-hidden
                      className="size-5 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-link rtl:-rotate-90 rtl:group-hover:-translate-x-0.5"
                    />
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <div className="sticky bottom-0 z-10 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6">
        <div className="mx-auto max-w-[44rem]">
          <QuestionBar placeholder={t("placeholder")} running={false} busy={starting} onAsk={start} />
        </div>
      </div>
    </main>
  );
}
