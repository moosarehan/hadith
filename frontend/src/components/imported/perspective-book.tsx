// Based on "Perspective Book" by Spell UI. See THIRD_PARTY.md for what was changed.
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A standing book, bound on the right as Arabic books are, so its page edges show on the left. */
export function PerspectiveBook({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span aria-hidden className="block w-full [perspective:900px]">
      <span className="relative block aspect-[5/7] w-full [transform:rotateY(24deg)] transition-transform duration-300 ease-out transform-3d group-hover:[transform:rotateY(4deg)] group-focus-visible:[transform:rotateY(4deg)]">
        <span className="absolute inset-y-[3px] left-0 block w-8 [transform:translateX(-1rem)_rotateY(-90deg)] bg-[repeating-linear-gradient(90deg,#fff_0_2px,#d5dcd8_2px_3px)]" />
        <span className={cn("absolute inset-0 block [transform:translateZ(-1rem)] rounded-[3px]", className)} />
        <span className={cn("absolute inset-0 grid [transform:translateZ(1rem)] place-items-center rounded-[3px] shadow-[inset_-10px_0_12px_-8px_rgb(0_0_0/0.55),inset_0_1px_0_rgb(255_255_255/0.14)]", className)}>
          {children}
        </span>
      </span>
    </span>
  );
}
