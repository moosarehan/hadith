"use client";

// Based on "AI Citation" by SmoothUI. See THIRD_PARTY.md for what was changed.
import { TriangleAlert } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";
import { cn } from "@/lib/utils";

/** Time for the pointer to cross from the link to its card. */
const CLOSE_DELAY_MS = 120;
const EDGE_GAP = 8;

/** A small link to a hadith. Pointing at it or focusing it shows its card, selecting it opens the source. */
export function Citation({
  label,
  name,
  warn,
  active,
  card,
  onSelect,
}: {
  label: string;
  /** What a screen reader says: the citation and its authenticity together. */
  name: string;
  warn: boolean;
  active: boolean;
  card: ReactNode;
  onSelect: (origin: DOMRect) => void;
}) {
  const reducedMotion = useReducedMotion();
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const closing = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const cardBox = useRef<HTMLSpanElement>(null);

  const show = () => {
    clearTimeout(closing.current);
    setOpen(true);
  };
  const hide = () => {
    closing.current = setTimeout(() => setOpen(false), CLOSE_DELAY_MS);
  };
  useEffect(() => () => clearTimeout(closing.current), []);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  // Keeps the card inside the window on small screens and in both writing directions.
  useLayoutEffect(() => {
    const box = open ? cardBox.current?.getBoundingClientRect() : null;
    if (!box) return;
    // The card may still be moved from the last time it was open.
    setShift((old) => {
      const [left, right] = [box.left - old, box.right - old];
      return left < EDGE_GAP ? EDGE_GAP - left : right > window.innerWidth - EDGE_GAP ? window.innerWidth - EDGE_GAP - right : 0;
    });
  }, [open]);

  return (
    <span className="relative inline-flex" onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide}>
      <button
        type="button"
        lang="en"
        dir="ltr"
        aria-label={name}
        aria-pressed={active}
        onClick={(event) => {
          setOpen(false);
          onSelect(event.currentTarget.getBoundingClientRect());
        }}
        className="group/chip inline-flex min-h-11 min-w-11 items-center"
      >
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border border-rule-strong bg-surface px-3 py-0.5 text-[0.94rem] font-semibold text-link transition-colors group-hover/chip:border-primary",
            active && "border-primary bg-highlight",
          )}
        >
          {warn ? <TriangleAlert aria-hidden className="size-4 shrink-0 text-caution" /> : null}
          {label}
        </span>
      </button>
      <AnimatePresence>
        {open ? (
          <span ref={cardBox} aria-hidden className="absolute bottom-[calc(100%-6px)] left-1/2 z-30 w-72 max-w-[calc(100vw-1rem)]" style={{ marginInlineStart: 0, translate: `calc(-50% + ${shift}px) 0` }}>
            <motion.span
              className="block rounded-card border border-rule-strong bg-surface p-3 shadow-soft"
              style={{ transformOrigin: "bottom center" }}
              initial={reducedMotion ? false : { opacity: 0, scale: 0.96, y: 4 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, transition: { duration: reducedMotion ? 0 : 0.12 } }}
              transition={{ duration: 0.16, ease: [0.2, 0, 0, 1] }}
            >
              {card}
            </motion.span>
          </span>
        ) : null}
      </AnimatePresence>
    </span>
  );
}
