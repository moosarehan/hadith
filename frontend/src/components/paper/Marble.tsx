"use client";

import { useEffect, useRef } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";
import { sheet, type Recipe } from "@/scene/marble";

interface MarbleProps {
  recipe: Recipe;
  w: number;
  h: number;
  zoom?: number;
  made?: number;
}

/** One sheet of marbled paper. It is decoration, so it is hidden from screen readers. */
export function Marble({ recipe, w, h, zoom = 1, made = 1 }: MarbleProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { seed, paper, comb } = recipe;
  useEffect(() => {
    const into = canvas.current;
    if (!into) return;
    // A sheet far down a long conversation is drawn when somebody comes near it.
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        observer.disconnect();
        sheet({ seed, paper, comb, w, h, zoom, made, into });
      },
      { rootMargin: "900px" },
    );
    observer.observe(into);
    return () => observer.disconnect();
  }, [seed, paper, comb, w, h, zoom, made]);
  return <canvas ref={canvas} aria-hidden="true" />;
}

/** How long the paper is worked for each stage, in milliseconds. */
export const combTime = (made: number) => (made <= 0.34 ? 1500 : made <= 0.72 ? 2600 : 1700);

/**
 * Works a sheet from its present state to another one, step by step. `draw` gets the state from 0
 * to 1 and says how wide the sheet may be drawn. Returns a function that stops the work.
 */
export function comb({ from, to, ms, draw, onEnd }: { from: number; to: number; ms: number; draw: (made: number) => void; onEnd?: () => void }): () => void {
  const start = performance.now();
  let frame = 0;
  const step = (now: number) => {
    const k = Math.min(1, Math.max(0, (now - start) / ms));
    draw(from + (to - from) * k);
    if (k < 1) frame = requestAnimationFrame(step);
    else onEnd?.();
  };
  step(start);
  return () => cancelAnimationFrame(frame);
}

/** The paper of a question that is still being checked. It is combed further with every stage. */
export function LiveMarble({ recipe, w, h, zoom = 1, made = 0 }: MarbleProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef(0);
  const calm = useReducedMotion();
  const { seed, paper, comb: pattern } = recipe;
  useEffect(() => {
    const into = canvas.current;
    if (!into) return;
    const draw = (at: number, scale: number) => {
      state.current = at;
      sheet({ seed, paper, comb: pattern, w: w * scale, h: h * scale, zoom, made: at, into });
    };
    if (calm || state.current === made) return draw(made, 1);
    return comb({ from: state.current, to: made, ms: combTime(made), draw: (at) => draw(at, 0.5), onEnd: () => draw(made, 1) });
  }, [seed, paper, pattern, w, h, zoom, made, calm]);
  return <canvas ref={canvas} aria-hidden="true" />;
}
