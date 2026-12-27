"use client";

import { useTranslations } from "next-intl";

import { Mark } from "@/components/paper/Mark";
import type { Stage, StatusText } from "@/lib/chat/progress";

const WORDS = { reading: "reading", searching: "searching", checking: "checking", writing: "checking", verifying: "comparing" } as const;

/** What the backend is doing now, in words. */
export function useStageText(): (text: StatusText | null) => string {
  const t = useTranslations();
  return (text) => {
    switch (text) {
      case null:
        return "";
      case "unknown":
      case "done":
      case "notFound":
        return t(`status.${text}`);
      default:
        return t(`book.${WORDS[text]}`);
    }
  };
}

/** The three stages of every search. A dot means that a stage is behind us. */
export function Stages({ step }: { step: Stage["step"] }) {
  const t = useTranslations("book");
  const words = [t(step > 1 ? "searched" : "searching"), t("checking"), t("comparing")];
  return (
    <ol className="stages">
      {words.map((word, index) => (
        <li key={index} className={index + 1 > step ? "later" : undefined} aria-current={index + 1 === step ? "step" : undefined}>
          <Mark done={index + 1 < step} />
          {word}
        </li>
      ))}
    </ol>
  );
}
