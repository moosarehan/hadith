"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, type ReactNode } from "react";

import { AnswerLeaf } from "@/components/answer/Answer";
import { Head } from "@/components/answer/Head";
import { Stages, useStageText } from "@/components/answer/Stages";
import { Failure, Unanswered } from "@/components/answer/Troubles";
import { useCovered } from "@/components/book/store";
import { Reading } from "@/components/book/Reading";
import { FollowUp } from "@/components/chat/FollowUp";
import { Header, ThreadHeader } from "@/components/layout/Header";
import { useReducedMotion } from "@/components/layout/Preferences";
import { api, ApiError, keys } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import type { Answer } from "@/lib/api/types";
import { ask, askAgain, progressOf, stop, useStreams, type Stream } from "@/lib/chat/streams";
import { turnsFrom } from "@/lib/chat/turns";
import { takeQuestion } from "@/lib/pendingQuestion";

const NOTHING = [] as const;

interface Leaf {
  question: string;
  answer: Answer | null;
  live: Stream | null;
}

export function Thread({ id }: { id: string }) {
  const t = useTranslations();
  const client = useQueryClient();
  const calm = useReducedMotion();
  const stageText = useStageText();
  const query = useQuery({ queryKey: keys.conversation(id), queryFn: ({ signal }) => api.conversation(id, signal) });
  const stream = useStreams((store) => store.streams[id]);
  // While the first question is checked, the book lies over this page and shows it.
  const covered = useCovered();
  const read = useRef<HTMLDivElement>(null);
  const running = stream?.phase === "running";

  const leaves = useMemo(() => leavesOf(turnsFrom(query.data?.messages ?? NOTHING), stream), [query.data, stream]);
  const many = leaves.length > 1;

  // A question that was interrupted by signing in again is asked now, once.
  useEffect(() => {
    const waiting = takeQuestion(id);
    if (waiting) void askAgain(client, id, waiting);
  }, [client, id]);

  // A long conversation opens at its latest question, and a new question comes into view.
  const count = leaves.length;
  const shown = useRef(0);
  useEffect(() => {
    if (count > 1 && count !== shown.current) {
      const last = read.current?.querySelectorAll("[data-turn]");
      last?.[last.length - 1]?.scrollIntoView({ block: "start", behavior: shown.current === 0 || calm ? "auto" : "smooth" });
    }
    shown.current = count;
  }, [count, calm]);

  const send = (question: string) => void ask(client, id, question);
  const again = (question: string) => void askAgain(client, id, question);
  const missing = query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422);
  const last = leaves.at(-1);
  const answered = last?.answer?.status === "answered";

  return (
    <Reading>
      {many ? null : <Header signedIn />}
      <div id="read" ref={read} tabIndex={-1} inert={covered} className={many ? "many" : undefined}>
        {many ? <ThreadHeader /> : null}
        <main id={covered ? undefined : "content"} tabIndex={-1} className={many ? "thread" : undefined}>
          <h1 className="sr">{query.data?.title ?? t("chat.thread")}</h1>
          <p role="status" className="sr" data-announce>
            {covered ? "" : stageText(progressOf(stream).text)}
          </p>
          {query.isPending && leaves.length === 0 ? <Plain>{<p className="aside">{t("common.loading")}</p>}</Plain> : null}
          {query.isError && !query.data && leaves.length === 0 ? (
            <Plain>
              <h2 role="alert" className="title">
                {missing ? t("chat.conversationMissing") : t("chat.conversationFailed")}
              </h2>
              {missing ? null : <p className="say">{t(`errors.${errorText(query.error)}`, { seconds: 0 })}</p>}
              <p>
                {missing ? (
                  <Link href="/chat" className="go">
                    {t("book.newQuestion")}
                  </Link>
                ) : (
                  <button type="button" className="go" onClick={() => void query.refetch()}>
                    {t("common.tryAgain")}
                  </button>
                )}
              </p>
            </Plain>
          ) : null}
          {leaves.map(({ question, answer, live }, index) =>
            answer ? (
              <AnswerLeaf key={answer.message_id} question={question} answer={answer} alone={!many} seen={!covered} onAsk={index === leaves.length - 1 && !running ? send : undefined} />
            ) : live?.phase === "running" ? (
              <Checking key="live" stream={live} />
            ) : live?.phase === "failed" ? (
              <Failure key="live" question={question} error={live.error} retryAt={live.retryAt} onRetry={() => again(question)} />
            ) : (
              <Unanswered key={`open-${index}`} question={question} message={t(live ? "status.stopped" : "chat.noAnswer")} onRetry={() => again(question)} />
            ),
          )}
          {many && answered ? (
            <div className="leafgrid closing">
              <p className="made">{t("book.made")}</p>
            </div>
          ) : null}
        </main>
      </div>
      {leaves.length === 0 && !query.isSuccess ? null : <FollowUp many={many} running={running} covered={covered} onAsk={send} onStop={() => stop(id)} />}
    </Reading>
  );
}

const Plain = ({ children }: { children: ReactNode }) => (
  <div className="leafgrid">
    <div className="under bare">{children}</div>
  </div>
);

/** A follow-up question while it is being checked, on its own leaf. */
export function Checking({ stream }: { stream: Stream }) {
  const { text, step, made } = progressOf(stream);
  const stageText = useStageText();
  return (
    <article data-turn data-phase="running" className="leafgrid turn">
      <div className="frame" />
      <Head live question={stream.question} made={made}>
        <span data-status={text ?? ""}>{stageText(text)}</span>
      </Head>
      <Stages step={step} />
    </article>
  );
}

/** The saved questions, and the one that is being answered now or was asked last. */
function leavesOf(saved: readonly { question: string; answer: Answer | null }[], stream: Stream | undefined): readonly Leaf[] {
  const finished = stream?.phase === "done" ? stream.answer : null;
  const savedAt = finished ? saved.findIndex((turn) => turn.answer?.message_id === finished.message_id) : -1;
  // Once something newer follows a finished answer, it is an ordinary saved one.
  const live = stream && (savedAt === -1 || savedAt === saved.length - 1) ? stream : null;
  const last = saved.at(-1);
  // The backend may already list the question that is being answered right now.
  const listed = live !== null && last?.question === live.question && (last.answer === null || savedAt !== -1);
  const before = (listed ? saved.slice(0, -1) : saved).map((turn): Leaf => ({ ...turn, live: null }));
  return live ? [...before, { question: live.question, answer: live.answer, live }] : before;
}
