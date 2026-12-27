"use client";

import { useEffect, useRef, type RefObject } from "react";

import { isRightToLeft } from "@/lib/i18n/script";

/** What stands in the empty line, one after the other. An empty line asks the one that is shown. */
export const EXAMPLES = ["Hadith about patience", "Sabr par hadith", "صبر کے بارے میں حدیث", "Bukhari 1302"] as const;

export function Ghost({ shown, running }: { shown: RefObject<string>; running: boolean }) {
  const ghost = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const element = ghost.current;
    if (!running || !element) return;
    let change: ReturnType<typeof setTimeout> | undefined;
    const timer = setInterval(() => {
      const field = element.previousElementSibling;
      if (document.hidden || (field instanceof HTMLInputElement && field.value !== "")) return;
      element.classList.add("out");
      change = setTimeout(() => {
        const index = EXAMPLES.findIndex((example) => example === shown.current);
        const next = EXAMPLES[(index + 1) % EXAMPLES.length] ?? EXAMPLES[0];
        shown.current = next;
        element.textContent = next;
        element.classList.toggle("u", isRightToLeft(next));
        element.classList.replace("out", "in");
        element.getBoundingClientRect();
        element.classList.remove("in");
      }, 360);
    }, 3600);
    return () => {
      clearInterval(timer);
      clearTimeout(change);
      element.classList.remove("out", "in");
    };
  }, [running, shown]);
  return (
    <span ref={ghost} className="ghost" aria-hidden="true">
      {EXAMPLES[0]}
    </span>
  );
}
