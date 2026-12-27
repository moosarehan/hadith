/**
 * The eight-pointed star and the cross that fits between four of them, as plain numbers. The 3D tiles
 * and the SVG version are both drawn from these outlines, so they are always the same shapes. The star has radius 1 and y points up.
 */
export type Point = readonly [x: number, y: number];

export const POINTS = 8;
/** A star that moves is made of eight outer pieces and the centre. */
export const CENTRE = POINTS;
export const PIECES = POINTS + 1;
const STEP = Math.PI / 4;
const HALF = STEP / 2;

/** Where the sides of two overlapping squares cross. */
const NOTCH = Math.cos(STEP) / Math.cos(HALF);
const CENTRE_TIP = 0.56;
const CENTRE_NOTCH = CENTRE_TIP * NOTCH;
/** Half the width of the gap between two pieces. */
const GAP = 0.018;

const polar = (radius: number, angle: number): Point => [radius * Math.cos(angle), radius * Math.sin(angle)];

/** Angle of outer piece `index`. Piece 0 points straight up, and the rest follow clockwise. */
export const pieceAngle = (index: number) => Math.PI / 2 - index * STEP;

/** Moves every side of a counter-clockwise outline inwards by `distance`. */
export function inset(points: readonly Point[], distance: number): Point[] {
  const count = points.length;
  const at = (index: number) => points[(index + count) % count] as Point;
  return points.map((_, index) => {
    const [before, here, after] = [at(index - 1), at(index), at(index + 1)];
    const normal = (a: Point, b: Point): Point => {
      const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
      return [-(b[1] - a[1]) / length, (b[0] - a[0]) / length];
    };
    const first = normal(before, here);
    const second = normal(here, after);
    const scale = distance / (1 + first[0] * second[0] + first[1] * second[1]);
    return [here[0] + (first[0] + second[0]) * scale, here[1] + (first[1] + second[1]) * scale];
  });
}

/** Two overlapping squares, joined into one outline. */
export function starOutline(radius = 1): Point[] {
  return Array.from({ length: POINTS * 2 }, (_, index) =>
    polar(index % 2 === 0 ? radius : radius * NOTCH, Math.PI / 2 + index * HALF),
  );
}

/** One of the eight pieces, drawn in place: it holds a point of the star and grips the centre. */
export function outerPiece(index: number): Point[] {
  const angle = pieceAngle(index);
  return inset(
    [
      polar(1, angle),
      polar(NOTCH, angle + HALF),
      polar(CENTRE_TIP, angle + HALF),
      polar(CENTRE_NOTCH, angle),
      polar(CENTRE_TIP, angle - HALF),
      polar(NOTCH, angle - HALF),
    ],
    GAP,
  );
}

/** The centre is a smaller star, so after a turn of 45 degrees it fits its place again. */
export function centrePiece(): Point[] {
  const outline = Array.from({ length: POINTS * 2 }, (_, index) =>
    polar(index % 2 === 0 ? CENTRE_TIP : CENTRE_NOTCH, Math.PI / 2 + HALF + index * HALF),
  );
  return inset(outline, GAP);
}

/**
 * The cross that is left between four stars of radius 1 whose tips touch, centred on zero. It is the
 * other half of the star-and-cross pattern of tiled walls.
 */
export function crossOutline(): Point[] {
  const a = Math.cos(STEP);
  const b = 1 - a;
  // One quarter, going clockwise from the lower tip. The others are the same, turned by 90 degrees.
  let quarter: Point[] = [[0, -1], [-b, -a], [-b, -b], [-a, -b]];
  const points: Point[] = [];
  for (let turn = 0; turn < 4; turn++) {
    points.push(...quarter);
    quarter = quarter.map(([x, y]) => [y, -x]);
  }
  return points.reverse();
}

export const svgPath = (points: readonly Point[], scale = 1) =>
  `M${points.map(([x, y]) => `${(x * scale).toFixed(3)} ${(-y * scale).toFixed(3)}`).join("L")}Z`;
