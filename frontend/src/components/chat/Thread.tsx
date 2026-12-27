"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AnswerView, FoundSources } from "@/components/chat/AnswerView";
import { QuestionBar, type QuestionBarHandle } from "@/components/chat/QuestionBar";
import { SourcesDrawer, SourcesPanel, type Chosen } from "@/components/chat/Sources";
import { Draft, Failure, Question, StatusLine, Unanswered } from "@/components/chat/StreamParts";
import { useStickToEnd } from "@/components/chat/useStickToEnd";
import { ProgressiveBlur } from "@/components/imported/progressive-blur";
import { useMediaQuery } from "@/components/layout/Preferences";
import { Button } from "@/components/ui/button";
import { api, ApiError, keys } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { ask, askAgain, progressOf, stop, useStreams } from "@/lib/chat/streams";
import { turnsFrom } from "@/lib/chat/turns";
import { takeQuestion } from "@/lib/pendingQuestion";

const NOTHING = [] as const;

/** Stands for the question that is still being answered, which has no message of its own yet. */
const LIVE = "live";

export function Thread({ id }: { id: string }) {
  const t = useTranslations();
  const client = useQueryClient();
  const wide = useMediaQuery("(min-width: 80rem)");
  const query = useQuery({ queryKey: keys.conversation(id), queryFn: ({ signal }) => api.conversation(id, signal) });
  const stream = useStreams((store) => store.streams[id]);
  const running = stream?.phase === "running";
  const { star, text } = progressOf(stream);
  const { setScroller, setContent, away, toEnd } = useStickToEnd(running);
  const bar = useRef<QuestionBarHandle>(null);
  const origin = useRef<HTMLElement | null>(null);
  const [selected, setSelected] = useState<{ messageId: string; chosen: Chosen | null } | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const saved = useMemo(() => turnsFrom(query.data?.messages ?? NOTHING), [query.data]);
  const finished = stream?.phase === "done" ? stream.answer : null;
  const savedAt = finished ? saved.findIndex((turn) => turn.answer?.message_id === finished.message_id) : -1;
  // A finished answer keeps its place under the status line until something newer follows it.
  const live = stream && (savedAt === -1 || savedAt === saved.length - 1) ? stream : null;
  // The backend may already list the question that is being answered right now.
  const last = saved.at(-1);
  const listed = live !== null && last?.question === live.question && (last.answer === null || savedAt !== -1);
  const turns = listed ? saved.slice(0, -1) : saved;

  const answers = [...turns.map((turn) => turn.answer), live?.answer ?? null].filter((answer) => answer !== null);
  // Without a choice, the sources belong to the latest answer, even if it has none. Hadiths of an
  // earlier answer beside "No matching hadith found" would look like its sources.
  // A choice made before the answer arrived belongs to that answer once it is here.
  const picked = selected?.messageId === LIVE ? (live?.answer?.message_id ?? LIVE) : selected?.messageId;
  const shown = answers.find((answer) => answer.message_id === picked) ?? answers.at(-1);
  const early = live !== null && live.answer === null && live.hadiths.length > 0;
  // The further hadiths are opened from the answer. The panel shows them once one of them was chosen.
  const further = shown?.more_hadiths ?? NOTHING;
  const showLive = live !== null && live.hadiths.length > 0 && (!selected || picked === LIVE);
  const main = showLive ? live.hadiths : (shown?.hadiths ?? NOTHING);
  const hadiths = further.some(({ hadith_id }) => hadith_id === selected?.chosen?.hadithId) ? [...main, ...further] : main;
  const chosen = (picked === LIVE ? showLive : shown?.message_id === picked) ? (selected?.chosen ?? null) : null;
  const sourceKey = showLive && early ? LIVE : shown?.message_id;

  // A question that was interrupted by signing in again is asked now, once.
  useEffect(() => {
    const waiting = takeQuestion(id);
    if (waiting) void askAgain(client, id, waiting);
  }, [client, id]);

  const wantsDetail = finished?.status === "needs_clarification";
  useEffect(() => {
    if (wantsDetail) bar.current?.focus();
  }, [wantsDetail, finished]);

  const open = useCallback(
    (messageId: string) => (hadithId: string, from: DOMRect) => {
      origin.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setSelected((old) => ({ messageId, chosen: { hadithId, origin: from, turn: (old?.chosen?.turn ?? 0) + 1 } }));
      // The pressed link is painted first. The drawer is much more work and follows a moment later.
      if (!wide) requestAnimationFrame(() => setTimeout(() => setDrawerOpen(true)));
    },
    [wide],
  );

  const leaveSources = () => origin.current?.focus();

  function submit(question: string) {
    setSelected(null);
    void ask(client, id, question);
    toEnd();
  }

  const again = (question: string) => {
    void askAgain(client, id, question);
    toEnd();
  };

  const missing = query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422);
  return (
    <div className="flex min-h-0 flex-1">
      <main
        id="content"
        ref={setScroller}
        tabIndex={-1}
        className="relative flex min-w-0 flex-1 scroll-pb-40 flex-col overflow-y-auto overscroll-contain outline-none"
      >
        <div ref={setContent} className="mx-auto grid w-full max-w-[44rem] flex-1 content-start gap-10 px-4 pt-6 pb-10 sm:px-6 lg:pt-10">
          <h1 className="sr-only">{query.data?.title ?? t("chat.thread")}</h1>
          {query.isPending && !live ? <p className="text-muted">{t("common.loading")}</p> : null}
          {query.isError && !query.data && !live ? (
            missing ? (
              <div className="grid justify-items-start gap-3">
                <p role="alert">{t("chat.conversationMissing")}</p>
                <Button asChild>
                  <Link href="/chat">{t("chat.newConversation")}</Link>
                </Button>
              </div>
            ) : (
              <div className="grid justify-items-start gap-3">
                <p role="alert">
                  {t("chat.conversationFailed")} {t(`errors.${errorText(query.error)}`, { seconds: 0 })}
                </p>
                <Button variant="outline" onClick={() => void query.refetch()}>
                  {t("common.tryAgain")}
                </Button>
              </div>
            )
          ) : null}
          {turns.map((turn, index) => (
            <section key={turn.answer?.message_id ?? `open-${index}`} data-turn className="grid gap-4 border-b border-rule pb-10 last-of-type:border-b-0 last-of-type:pb-0">
              {turn.question ? <Question text={turn.question} /> : null}
              {turn.answer ? (
                <AnswerView
                  answer={turn.answer}
                  activeHadith={turn.answer.message_id === picked ? (chosen?.hadithId ?? null) : null}
                  onOpen={open(turn.answer.message_id)}
                />
              ) : (
                <Unanswered message={t("chat.noAnswer")} onRetry={() => again(turn.question)} />
              )}
            </section>
          ))}
          {/* This section is always there, so that its status line is announced from the first word on. */}
          <section data-turn={live ? "" : undefined} data-phase={live?.phase} className="grid gap-4">
            {live ? <Question text={live.question} /> : null}
            <StatusLine star={star} text={text}>
              {live?.phase === "stopped" ? <Unanswered message={t("status.stopped")} onRetry={() => again(live.question)} /> : null}
              {live?.phase === "failed" ? <Failure error={live.error} retryAt={live.retryAt} onRetry={() => again(live.question)} /> : null}
            </StatusLine>
            {live ? (
              live.answer ? (
                <AnswerView
                  announced
                  answer={live.answer}
                  activeHadith={live.answer.message_id === picked ? (chosen?.hadithId ?? null) : null}
                  onOpen={open(live.answer.message_id)}
                />
              ) : (
                <>
                  <Draft statements={live.draft} />
                  <FoundSources
                    hadiths={live.hadiths}
                    notices={live.notices}
                    running={live.phase === "running"}
                    activeHadith={picked === LIVE ? (chosen?.hadithId ?? null) : null}
                    onOpen={open(LIVE)}
                  />
                </>
              )
            ) : null}
          </section>
        </div>
        {missing ? null : (
          <div className="sticky bottom-0 z-10 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6">
            <ProgressiveBlur className="-top-8 bottom-0" />
            <div className="relative mx-auto max-w-[44rem]">
              {away ? (
                <Button variant="outline" className="absolute -top-14 left-1/2 -translate-x-1/2 whitespace-nowrap shadow-soft" onClick={toEnd}>
                  <ArrowDown aria-hidden />
                  {t("chat.scrollToLatest")}
                </Button>
              ) : null}
              <QuestionBar ref={bar} placeholder={t("chat.followUpPlaceholder")} running={running} onAsk={submit} onStop={() => stop(id)} />
            </div>
          </div>
        )}
      </main>
      {wide ? (
        <SourcesPanel hadiths={hadiths} chosen={chosen} onLeave={leaveSources} />
      ) : (
        <SourcesDrawer
          hadiths={hadiths}
          chosen={chosen}
          open={drawerOpen}
          onOpenChange={setDrawerOpen}
          onLeave={leaveSources}
          onShowList={() => setSelected((old) => old && { ...old, chosen: null })}
          onChoose={(hadithId, from) => sourceKey && setSelected({ messageId: sourceKey, chosen: { hadithId, origin: from, turn: 0 } })}
        />
      )}
    </div>
  );
}
