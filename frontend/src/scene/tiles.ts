/**
 * The mosaic of the start page: a fragment of a star-and-cross wall around one star in nine pieces.
 * The star has radius 1, so neighbouring stars stand 2 apart.
 */
export type Tone = "emerald" | "jade" | "ink" | "porcelain";

export interface Tile {
  shape: "star" | "cross";
  x: number;
  y: number;
  tone: Tone;
  /** How far from the middle. Tiles arrive and rise in this order. */
  ring: number;
}

/** Half the width of the joint between two tiles. */
export const JOINT = 0.035;
/** The mosaic fits into a square of this side. */
export const EXTENT = 8.3;

const around = (x: number, y: number) =>
  [
    [x, y],
    [-y, x],
    [-x, -y],
    [y, -x],
  ] as const;

const ringOf = (shape: Tile["shape"], tone: Tone, ring: number, x: number, y: number): Tile[] =>
  around(x, y).map(([px, py]) => ({ shape, tone, ring, x: px, y: py }));

export const TILES: readonly Tile[] = [
  ...ringOf("cross", "porcelain", 1, 1, 1),
  ...ringOf("star", "ink", 2, 2, 0),
  ...ringOf("star", "jade", 3, 2, 2),
  ...ringOf("cross", "porcelain", 4, 3, 1),
  ...ringOf("cross", "porcelain", 4, 1, 3),
];
