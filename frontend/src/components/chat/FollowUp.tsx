"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { cleanQuestion, MAX_QUESTION } from "@/lib/chat/question";

/** The ruled bar at the foot of a finished page. While a question is checked, it can stop it. */
export function FollowUp({ many, running, covered, onAsk, onStop }: { many: boolean; running: boolean; covered: boolean; onAsk: (question: string) => void; onStop: () => void }) {
  const t = useTranslations("book");
  const chat = useTranslations("chat");
  const [text, setText] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    const question = cleanQuestion(text);
    if (question === "" || running) return;
    setText("");
    onAsk(question);
  }

  const form = (
    <form className={many ? "ruled ask-bar" : "ruled"} autoComplete="off" onSubmit={submit} inert={covered} aria-label={t("followUp")}>
      <label className="sr" htmlFor="question">
        {t("followUp")}
      </label>
      <input id="question" dir="auto" maxLength={MAX_QUESTION} enterKeyHint="send" placeholder={t("followUp")} value={text} onChange={(event) => setText(event.target.value)} />
      {running ? (
        // The key makes this a different button, so a second press on Ask can never stop the answer.
        <button key="stop" type="button" className="go" onClick={onStop}>
          {chat("stop")}
        </button>
      ) : (
        <button key="ask" type="submit" className="go">
          {t("ask")}
        </button>
      )}
    </form>
  );
  return many ? (
    form
  ) : (
    <div id="more">
      <div className="lane">{form}</div>
    </div>
  );
}
