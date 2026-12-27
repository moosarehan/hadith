import { centrePiece, crossOutline, inset, outerPiece, POINTS, starOutline, svgPath, type Point } from "@/scene/starGeometry";
import { EXTENT, JOINT, TILES } from "@/scene/tiles";

import styles from "./mosaic.module.css";

const moved = (points: readonly Point[], x: number, y: number): Point[] => points.map(([px, py]) => [px + x, py + y]);

const STAR = inset(starOutline(), JOINT);
const CROSS = inset(crossOutline(), JOINT);

/** The mosaic without 3D. The 3D one first appears exactly on top of it. */
export function Mosaic({ className }: { className?: string }) {
  return (
    <svg viewBox={`${-EXTENT / 2} ${-EXTENT / 2} ${EXTENT} ${EXTENT}`} aria-hidden className={className}>
      {TILES.map((tile, index) => (
        <path
          key={index}
          d={svgPath(moved(tile.shape === "star" ? STAR : CROSS, tile.x, tile.y))}
          fill={`var(--tile-${tile.tone})`}
          stroke={tile.tone === "porcelain" ? "var(--tile-line)" : "none"}
          strokeWidth={1}
          vectorEffect="non-scaling-stroke"
          className={styles.tile}
          style={{ "--ring": tile.ring } as React.CSSProperties}
        />
      ))}
      {Array.from({ length: POINTS }, (_, index) => (
        <path key={index} d={svgPath(outerPiece(index))} fill="var(--tile-emerald)" className={styles.tile} style={{ "--ring": 0 } as React.CSSProperties} />
      ))}
      <path d={svgPath(centrePiece())} fill="var(--tile-porcelain)" stroke="var(--tile-line)" strokeWidth={1} vectorEffect="non-scaling-stroke" className={styles.tile} style={{ "--ring": 0 } as React.CSSProperties} />
    </svg>
  );
}
