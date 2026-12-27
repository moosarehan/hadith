"use client";

// Based on "Number Ticker" by Magic UI. See THIRD_PARTY.md for what was changed.
import { useInView, useMotionValue, useSpring } from "motion/react";
import { useEffect, useRef } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";

/** Counts up to a number the first time it comes into view. A screen reader only hears the result. */
export function NumberTicker({ value, format, spoken }: { value: number; format: (value: number) => string; spoken?: string }) {
  const shown = useRef<HTMLSpanElement>(null);
  const motionValue = useMotionValue(0);
  const spring = useSpring(motionValue, { damping: 60, stiffness: 140 });
  const inView = useInView(shown, { once: true });
  const reducedMotion = useReducedMotion();
  const latest = useRef(format);

  // The number is written straight into the element, so a change of language has to be written too.
  useEffect(() => {
    latest.current = format;
    if (shown.current) shown.current.textContent = format(reducedMotion ? value : Math.round(spring.get()));
  });

  useEffect(() => {
    if (inView && !reducedMotion) motionValue.set(value);
  }, [inView, reducedMotion, motionValue, value]);

  useEffect(
    () =>
      spring.on("change", (current) => {
        if (shown.current) shown.current.textContent = latest.current(Math.round(current));
      }),
    [spring],
  );

  return (
    <>
      <span className="sr-only">{spoken ?? format(value)}</span>
      <span aria-hidden ref={shown}>
        {format(reducedMotion ? value : 0)}
      </span>
    </>
  );
}
