"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { AnswerLeaf } from "@/components/answer/Answer";
import { Failure } from "@/components/answer/Troubles";
import { Checking } from "@/components/chat/Thread";
import { FollowUp } from "@/components/chat/FollowUp";
import { HadithBody } from "@/components/hadith/Hadith";
import { LabelTable } from "@/components/hadith/LabelTable";
import { ThreadHeader } from "@/components/layout/Header";
import { Mark } from "@/components/paper/Mark";
import type { Answer, Hadith } from "@/lib/api/types";
import type { Stream } from "@/lib/chat/streams";

export interface Sample {
  first: { question: string; answer: Answer };
  second: string;
  states: { question: string; answer: Answer }[];
  failed: string;
  boxed: Hadith[];
}

const nothing = () => {};

/**
 * Sections 1, 3, 4 and 7 of design/prototype/pages.html, put together from the real components of
 * this site. It is only built for the comparison, and a test hands in what it shows.
 */
export function Sheet() {
  const t = useTranslations();
  const [sample, setSample] = useState<Sample | null>(null);
  // The sample is only there in the browser.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setSample((window as unknown as { sample: Sample }).sample), []);
  if (!sample) return null;
  const stream: Stream = {
    question: sample.second, phase: "running", status: "checking hadiths", stage: { text: "checking", step: 2, made: 0.62 },
    draft: [], hadiths: [], notices: [], answer: null, error: null, retryAt: 0,
  };
  const [evidence, ...others] = sample.states.map(({ question, answer }) => (
    <Case key={question} name={answer.status}>
      <AnswerLeaf question={question} answer={answer} alone={false} seen onAsk={nothing} />
    </Case>
  ));
  return (
    <div className="sheet samples">
      <section className="screen" id="s1">
        <ThreadHeader />
        <div className="thread">
          <AnswerLeaf question={sample.first.question} answer={sample.first.answer} alone={false} seen />
          <Checking stream={stream} />
        </div>
        <FollowUp many running covered={false} onAsk={nothing} onStop={nothing} />
      </section>
      <section className="screen" id="s3">
        <div className="cases">
          {evidence}
          <div>
            {others}
            <Case name="error">
              <Failure question={sample.failed} error={null} retryAt={0} onRetry={nothing} />
            </Case>
          </div>
        </div>
      </section>
      <section className="screen" id="s4">
        <div className="cases">
          <LabelTable />
          <div>
            {sample.boxed.map((hadith) => (
              <HadithBody key={hadith.hadith_id} hadith={hadith} mark="empty" link={false} />
            ))}
          </div>
        </div>
      </section>
      <section className="screen" id="s7">
        <div className="kit">
          <button className="go">{t("book.ask")}</button>
          <button className="go second">{t("common.cancel")}</button>
          <button className="go danger">{t("chat.delete")}</button>
          <button className="link">{t("book.browse")}</button>
          <div className="write" style={{ width: 260 }}>
            <input defaultValue="Hadith about patience" aria-label="Filled" />
          </div>
          <div className="write bad" style={{ width: 260 }}>
            <input defaultValue="sara@" aria-label="With an error" />
          </div>
          <Mark />
          <Mark done />
          <p id="say" className="on">
            {t("book.copied")}
          </p>
        </div>
      </section>
    </div>
  );
}

const Case = ({ name, children }: { name: string; children: ReactNode }) => (
  <div data-case={name}>{children}</div>
);
