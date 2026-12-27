"use client";

// Based on "Segmented Control" by Planes. See THIRD_PARTY.md for what was changed.
import { motion, useSpring } from "motion/react";
import { useCallback, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";

import { cn } from "@/lib/utils";

export interface SegmentedOption<Value extends string> {
  value: Value;
  label: string;
  /** The language the label itself is written in, when it is not the page's. */
  lang?: string;
}

const PILL_SPRING = { stiffness: 520, damping: 42, mass: 0.6 } as const;

/** One choice out of a few. It works like a group of radio buttons. */
export function SegmentedControl<Value extends string>({
  options,
  value,
  onChange,
  label,
  reducedMotion,
  className,
}: {
  options: readonly SegmentedOption<Value>[];
  value: Value;
  onChange: (value: Value) => void;
  label: string;
  reducedMotion: boolean;
  className?: string;
}) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const track = useRef<HTMLDivElement>(null);
  const placed = useRef(false);
  const [ready, setReady] = useState(false);
  const x = useSpring(0, PILL_SPRING);
  const width = useSpring(0, PILL_SPRING);
  const active = Math.max(
    options.findIndex((option) => option.value === value),
    0,
  );

  const place = useCallback(
    (jump: boolean) => {
      const button = buttons.current[active];
      if (!button) return;
      if (jump) {
        x.jump(button.offsetLeft);
        width.jump(button.offsetWidth);
      } else {
        x.set(button.offsetLeft);
        width.set(button.offsetWidth);
      }
      setReady(true);
    },
    [active, width, x],
  );

  useLayoutEffect(() => {
    place(reducedMotion || !placed.current);
    placed.current = true;
    const observer = new ResizeObserver(() => place(true));
    if (track.current) observer.observe(track.current);
    return () => observer.disconnect();
  }, [place, reducedMotion]);

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const rtl = getComputedStyle(event.currentTarget).direction === "rtl";
    const steps: Record<string, number> = {
      ArrowRight: index + (rtl ? -1 : 1),
      ArrowLeft: index + (rtl ? 1 : -1),
      ArrowDown: index + 1,
      ArrowUp: index - 1,
      Home: 0,
      End: options.length - 1,
    };
    const next = steps[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = (next + options.length) % options.length;
    const option = options[target];
    if (option) onChange(option.value);
    buttons.current[target]?.focus();
  }

  return (
    <div
      ref={track}
      role="radiogroup"
      aria-label={label}
      className={cn(
        "relative isolate inline-flex w-full rounded-full border border-rule bg-sunk p-1 select-none",
        className,
      )}
    >
      {ready ? (
        <motion.span
          aria-hidden
          style={{ x, width }}
          className="absolute inset-y-1 left-0 -z-10 rounded-full border border-control bg-surface shadow-rest"
        />
      ) : null}
      {options.map((option, index) => (
        <button
          key={option.value}
          ref={(node) => {
            buttons.current[index] = node;
          }}
          type="button"
          role="radio"
          lang={option.lang}
          aria-checked={index === active}
          tabIndex={index === active ? 0 : -1}
          onClick={() => onChange(option.value)}
          onKeyDown={(event) => onKeyDown(event, index)}
          className="min-h-11 min-w-0 flex-1 rounded-full px-3 text-muted transition-colors aria-checked:font-bold aria-checked:text-text"
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
