"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** How close to the end still counts as reading the newest lines. */
const NEAR = 96;
const GAP = 16;

/**
 * Keeps the newest lines in view, but only for somebody who is already at the end. A finished
 * answer stops at its question, so it can be read from its first line.
 */
export function useStickToEnd(running: boolean) {
  const [scroller, setScroller] = useState<HTMLElement | null>(null);
  const [content, setContent] = useState<HTMLElement | null>(null);
  const [away, setAway] = useState(false);
  const sticks = useRef(true);
  const follows = useRef(running);
  useEffect(() => {
    follows.current = running;
  }, [running]);

  const toEnd = useCallback(() => {
    sticks.current = true;
    scroller?.scrollTo({ top: scroller.scrollHeight });
  }, [scroller]);

  useEffect(() => {
    if (!scroller || !content) return;
    const isNear = () => scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < NEAR;
    let before = scroller.scrollTop;
    const onScroll = () => {
      // New lines can arrive before this event does. Only moving up means "I am reading here".
      if (isNear()) sticks.current = true;
      else if (scroller.scrollTop < before - 1) sticks.current = false;
      before = scroller.scrollTop;
      setAway(!isNear());
    };
    const onResize = () => {
      if (sticks.current) {
        const turns = content.querySelectorAll<HTMLElement>("[data-turn]");
        const last = turns.item(turns.length - 1);
        const start = last ? last.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - GAP : Infinity;
        scroller.scrollTop = follows.current ? scroller.scrollHeight : Math.min(scroller.scrollHeight, start);
      }
      setAway(!isNear());
    };
    const observer = new ResizeObserver(onResize);
    observer.observe(content);
    observer.observe(scroller);
    scroller.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      observer.disconnect();
      scroller.removeEventListener("scroll", onScroll);
    };
  }, [scroller, content]);

  return { setScroller, setContent, away, toEnd };
}
