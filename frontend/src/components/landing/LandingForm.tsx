"use client";

import { ArrowUp } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { detectLanguage } from "@/lib/i18n/script";
import { keepQuestion } from "@/lib/pendingQuestion";

const EXAMPLES = ["exampleOne", "exampleTwo", "exampleThree"] as const;

export function LandingForm({ signedIn }: { signedIn: boolean }) {
  const t = useTranslations("landing");
  const chat = useTranslations("chat");
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [empty, setEmpty] = useState(false);
  const field = useRef<HTMLInputElement>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (question.trim() === "") {
      setEmpty(true);
      field.current?.focus();
      return;
    }
    // The chat page asks it. Without an account the question waits in this tab until sign-in is done.
    keepQuestion(question.trim());
    router.push(signedIn ? "/chat" : "/login?next=%2Fchat");
  }

  function use(example: string) {
    setQuestion(example);
    setEmpty(false);
    field.current?.focus();
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-3">
      <div className="grid gap-1 rounded-(--radius-bar) border border-control bg-surface p-2 ps-4 shadow-soft transition-colors focus-within:border-focus focus-within:outline-2 focus-within:outline-focus">
        <label htmlFor="question" className="pt-1 text-sm font-semibold text-muted">
          {t("questionLabel")}
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={field}
            id="question"
            dir={question === "" ? undefined : "auto"}
            autoComplete="off"
            enterKeyHint="send"
            maxLength={4000}
            placeholder={t("placeholder")}
            className="min-h-12 flex-[1_1_12rem] bg-transparent text-lg text-ellipsis outline-none placeholder:text-muted"
            value={question}
            aria-invalid={empty || undefined}
            aria-describedby={empty ? "question-error" : undefined}
            onChange={(event) => {
              setQuestion(event.target.value);
              setEmpty(false);
            }}
          />
          <Button type="submit" size="large" className="ms-auto">
            {t("ask")}
            <ArrowUp aria-hidden />
          </Button>
        </div>
      </div>
      <p id="question-error" role="alert" className="text-danger empty:hidden">
        {empty ? t("emptyQuestion") : null}
      </p>
      <ul aria-label={chat("examplesLabel")} className="flex flex-wrap gap-2">
        {EXAMPLES.map((key) => (
          <li key={key}>
            <button
              type="button"
              onClick={() => use(chat(key))}
              className="min-h-11 rounded-full border border-rule-strong px-4 text-muted transition-colors hover:border-primary hover:text-text"
            >
              <span lang={detectLanguage(chat(key))} dir="auto">
                {chat(key)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </form>
  );
}
