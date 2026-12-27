"use client";

import { useInView } from "motion/react";
import { useRef } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";

/**
 * The four things that happen to a question, joined by one line that is drawn when the list comes
 * into view. The words are all there from the start; only the line moves.
 */
export function Steps({ steps }: { steps: readonly { title: string; text: string }[] }) {
  const list = useRef<HTMLOListElement>(null);
  const seen = useInView(list, { once: true, amount: 0.4 });
  const reducedMotion = useReducedMotion();
  const drawn = seen || reducedMotion;
  return (
    <ol ref={list} className="relative grid gap-8 lg:grid-cols-4 lg:gap-6">
      {steps.map((step, index) => (
        <li key={step.title} className="relative grid grid-cols-[2.5rem_1fr] content-start gap-x-4 lg:grid-cols-1 lg:gap-y-4">
          {index < steps.length - 1 ? (
            <span
              aria-hidden
              data-drawn={drawn}
              className="absolute start-[calc(1.25rem-1px)] top-11 -bottom-7 w-0.5 origin-top bg-primary transition-transform duration-500 ease-out data-[drawn=false]:scale-y-0 lg:start-12 lg:-end-4 lg:top-[calc(1.25rem-1px)] lg:bottom-auto lg:h-0.5 lg:w-auto lg:data-[drawn=false]:scale-x-0 lg:data-[drawn=false]:scale-y-100 lg:ltr:origin-left lg:rtl:origin-right"
              style={{ transitionDelay: `${index * 350}ms` }}
            />
          ) : null}
          <span aria-hidden className="grid size-10 place-items-center rounded-full border-2 border-primary bg-surface font-bold text-link tabular-nums">
            {index + 1}
          </span>
          <div className="grid gap-1.5">
            <h3 className="headline text-lg lang-en:leading-snug">{step.title}</h3>
            <p className="text-muted">{step.text}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
