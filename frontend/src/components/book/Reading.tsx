"use client";

import { useEffect, useRef, type ReactNode } from "react";

import { useCovered } from "@/components/book/store";

/** A finished page. It fades in over the book, and takes the focus once it can be read. */
export function Reading({ children }: { children: ReactNode }) {
  const covered = useCovered();
  const was = useRef(covered);
  useEffect(() => {
    if (was.current && !covered) document.getElementById("read")?.focus({ preventScroll: true });
    was.current = covered;
  }, [covered]);
  return <div className={covered ? undefined : "reading"}>{children}</div>;
}
