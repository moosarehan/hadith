import { centrePiece, outerPiece, POINTS, pieceAngle, starOutline, svgPath } from "@/scene/starGeometry";
import type { StarState } from "@/scene/starStates";
import { cn } from "@/lib/utils";

import styles from "./star.module.css";

const OUTER = Array.from({ length: POINTS }, (_, index) => ({
  path: svgPath(outerPiece(index)),
  x: Math.cos(pieceAngle(index)).toFixed(4),
  y: (-Math.sin(pieceAngle(index))).toFixed(4),
}));
const CENTRE = svgPath(centrePiece());
const OUTLINE = svgPath(starOutline(1.06));

/** The star without 3D. It shows the same states, one still position for each state. */
export function Star({ state = "rest", className }: { state?: StarState; className?: string }) {
  return (
    <svg viewBox="-1.36 -1.36 2.72 2.72" aria-hidden className={cn(styles.star, className)} data-star={state}>
      <path d={OUTLINE} className={styles.recess} />
      {OUTER.map((piece, index) => (
        <path
          key={index}
          d={piece.path}
          className={styles.piece}
          style={{ "--x": piece.x, "--y": piece.y, "--i": index } as React.CSSProperties}
        />
      ))}
      <path d={CENTRE} className={cn(styles.piece, styles.centre)} />
    </svg>
  );
}
