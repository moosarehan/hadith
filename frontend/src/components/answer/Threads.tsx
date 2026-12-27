"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { useReducedMotion } from "@/components/layout/Preferences";

export interface Thread {
  note: number;
  row: number;
  /** The first thread of a note in a long conversation is a straight line drawn by the style sheet. */
  straight: boolean;
}

/**
 * The red threads that tie each note to its hadiths. They start above the note, run to the edge of
 * its column and bend to the citation. The page is the element around them.
 */
export function Threads({ threads, hot, seen }: { threads: readonly Thread[]; hot: { note?: number; row?: number } | null; seen: boolean }) {
  const [paths, setPaths] = useState<readonly string[]>([]);
  const svg = useRef<SVGSVGElement>(null);
  const calm = useReducedMotion();
  const ready = paths.length > 0;

  useLayoutEffect(() => {
    const element = svg.current?.parentElement;
    if (!element) return;
    const arrange = () => {
      const origin = element.getBoundingClientRect();
      const rtl = getComputedStyle(element).direction === "rtl";
      setPaths(
        threads.map(({ note, row, straight }) => {
          const from = element.querySelector(`[data-note="${note}"]`)?.getBoundingClientRect();
          const heading = element.querySelector(`[data-row="${row}"] .cite`);
          if (!from || !heading || straight) return "";
          const range = document.createRange();
          range.selectNodeContents(heading);
          const to = range.getBoundingClientRect();
          const [y0, y1] = [from.top - origin.top - 8, to.top + to.height / 2 - origin.top];
          const [x0, x1] = [(rtl ? from.right : from.left) - origin.left, (rtl ? to.right + 12 : to.left - 12) - origin.left];
          const bend = (rtl ? from.left - 22 : from.right + 22) - origin.left;
          const side = rtl ? -1 : 1;
          return `M${x0} ${y0}H${bend}C${bend + side * 14} ${y0} ${x1 - side * 30} ${y1} ${x1} ${y1}`;
        }),
      );
      // On a phone the frame ends above the closing words, which stand in the same column.
      const made = element.querySelector<HTMLElement>(":scope > .made");
      element.style.setProperty("--made", made ? `${made.offsetHeight + 48}px` : "0px");
    };
    arrange();
    const observer = new ResizeObserver(arrange);
    observer.observe(element);
    let here = true;
    void document.fonts?.ready.then(() => here && arrange());
    return () => {
      here = false;
      observer.disconnect();
    };
  }, [threads]);

  // The threads draw themselves when the hadith they lead to comes into view.
  useEffect(() => {
    const element = svg.current?.parentElement;
    if (!seen || !ready || !element) return;
    const lines = [...(svg.current?.children ?? [])] as SVGPathElement[];
    if (calm || typeof lines[0]?.getTotalLength !== "function") return;
    const rtl = getComputedStyle(element).direction === "rtl";
    for (const line of lines) {
      const length = line.getTotalLength() || 1;
      line.style.transition = "none";
      line.style.strokeDasharray = `${length}`;
      line.style.strokeDashoffset = `${rtl ? -length : length}`;
      line.getBoundingClientRect();
      line.style.transition = "";
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          observer.unobserve(entry.target);
          const row = Number(entry.target.closest<HTMLElement>("[data-row]")?.dataset.row);
          threads.forEach((thread, index) => {
            const line = lines[index];
            if (thread.row === row && line) line.style.strokeDashoffset = "0";
          });
        }
      },
      { rootMargin: "0px 0px -12% 0px" },
    );
    element.querySelectorAll("[data-row] > .had").forEach((row) => observer.observe(row));
    // A thread whose length changes later, for example in a wider window, is shown whole.
    const whole = () => lines.forEach((line) => (line.style.strokeDasharray = "none"));
    addEventListener("resize", whole);
    return () => {
      observer.disconnect();
      removeEventListener("resize", whole);
      whole();
    };
  }, [seen, ready, calm, threads]);

  return (
    <svg ref={svg} className="threads" aria-hidden="true">
      {paths.map((d, index) => {
        const thread = threads[index];
        const on = thread !== undefined && hot !== null && (hot.note === thread.note || hot.row === thread.row);
        return <path key={index} d={d} className={on ? "hot" : undefined} />;
      })}
    </svg>
  );
}
