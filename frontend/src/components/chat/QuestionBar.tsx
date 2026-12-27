"use client";

import { ArrowUp, Square } from "lucide-react";
import { useTranslations } from "next-intl";
import { useImperativeHandle, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { cleanQuestion, countCharacters, MAX_QUESTION, SHOW_LIMIT_BELOW } from "@/lib/chat/question";
import { cn } from "@/lib/utils";

const MAX_LINES = 6;

export interface QuestionBarHandle {
  focus: () => void;
}

export function QuestionBar({
  placeholder,
  running,
  busy = false,
  onAsk,
  onStop,
  ref,
}: {
  placeholder: string;
  running: boolean;
  /** A question is being sent, but there is nothing to stop yet. */
  busy?: boolean;
  onAsk: (question: string) => void;
  onStop?: () => void;
  ref?: Ref<QuestionBarHandle>;
}) {
  const t = useTranslations("chat");
  const field = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  useImperativeHandle(ref, () => ({ focus: () => field.current?.focus() }), []);

  // Grows with the text up to six lines, then scrolls.
  useLayoutEffect(() => {
    const element = field.current;
    if (!element) return;
    const style = getComputedStyle(element);
    const padding = Number.parseFloat(style.paddingTop) + Number.parseFloat(style.paddingBottom);
    element.style.height = "";
    // An empty field keeps the height the server drew, even where its hint would wrap.
    if (text === "") return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, Number.parseFloat(style.lineHeight) * MAX_LINES + padding)}px`;
  }, [text]);

  const question = cleanQuestion(text);
  const left = MAX_QUESTION - countCharacters(question);
  const canAsk = question !== "" && left >= 0 && !running && !busy;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canAsk) return;
    setText("");
    onAsk(question);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    // While a word is still being composed, Enter belongs to the keyboard and not to us.
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    submit();
  }

  return (
    <form onSubmit={submit}>
      <div className="rounded-(--radius-bar) border border-control bg-surface shadow-soft transition-colors focus-within:border-focus focus-within:outline-2 focus-within:outline-focus">
        <div className="relative flex items-end gap-2 p-2">
          <label htmlFor="question" className="sr-only">
            {t("questionLabel")}
          </label>
          <textarea
            ref={field}
            id="question"
            rows={1}
            dir={text === "" ? undefined : "auto"}
            enterKeyHint="send"
            placeholder={placeholder}
            value={text}
            aria-describedby={left < SHOW_LIMIT_BELOW ? "question-limit" : undefined}
            aria-invalid={left < 0 || undefined}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={onKeyDown}
            className="min-h-11 min-w-0 flex-1 resize-none self-center bg-transparent px-2 py-2 text-base text-text outline-none sm:px-3 sm:text-lg placeholder:text-muted focus-visible:outline-none"
          />
          {running ? (
            // The key makes this a different button, so a second press on Ask can never stop the answer.
            <Button key="stop" variant="outline" className="rounded-[14px]" onClick={onStop}>
              <Square aria-hidden className="fill-current" />
              {t("stop")}
            </Button>
          ) : (
            <Button key="ask" type="submit" className="rounded-[14px]" aria-disabled={!canAsk}>
              {t("ask")}
              <ArrowUp aria-hidden />
            </Button>
          )}
        </div>
        <p id="question-limit" role="status" className={cn("px-5 pb-2 text-sm empty:hidden", left < 0 ? "text-danger" : "text-muted")}>
          {left < 0 ? t("tooLong", { count: -left }) : left < SHOW_LIMIT_BELOW ? t("charactersLeft", { count: left }) : null}
        </p>
      </div>
    </form>
  );
}
