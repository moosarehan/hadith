"use client";

// Based on the icon change of "Button Copy" by SmoothUI. See THIRD_PARTY.md for what was changed.
import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";

/** The old icon drops away while the new one comes in from above. `id` names the icon shown. */
export function IconSwap({ id, children }: { id: string; children: ReactNode }) {
  const reducedMotion = useReducedMotion();
  return (
    <span aria-hidden className="relative grid size-[1.15rem] place-items-center overflow-hidden">
      <AnimatePresence initial={false}>
        <motion.span
          key={id}
          className="absolute inset-0 grid place-items-center"
          initial={reducedMotion ? false : { opacity: 0, y: -9, scale: 0.95 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={reducedMotion ? { opacity: 0, transition: { duration: 0 } } : { opacity: 0, y: 9, scale: 0.95 }}
          transition={{ type: "spring", duration: reducedMotion ? 0 : 0.25, bounce: 0.1 }}
        >
          {children}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}
