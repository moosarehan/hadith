type Point = readonly [number, number];
export type Corners = readonly [Point, Point, Point, Point];

/** The CSS matrix that lays a box of `w` by `h` pixels on four corners of the screen. */
export function fit(w: number, h: number, [a, b, c, d]: Corners): string {
  const [dx1, dx2, dx3] = [b[0] - c[0], d[0] - c[0], a[0] - b[0] + c[0] - d[0]];
  const [dy1, dy2, dy3] = [b[1] - c[1], d[1] - c[1], a[1] - b[1] + c[1] - d[1]];
  const D = dx1 * dy2 - dx2 * dy1;
  const g = (dx3 * dy2 - dx2 * dy3) / D;
  const k = (dx1 * dy3 - dx3 * dy1) / D;
  const [A, B] = [b[0] - a[0] + g * b[0], d[0] - a[0] + k * d[0]];
  const [E, F] = [b[1] - a[1] + g * b[1], d[1] - a[1] + k * d[1]];
  return `matrix3d(${A / w},${E / w},0,${g / w},${B / h},${F / h},0,${k / h},0,0,1,0,${a[0]},${a[1]},0,1)`;
}

/** A page that lies square and at its own size is put on whole pixels, which keeps its text sharp. */
export function pin(element: HTMLElement, corners: Corners) {
  const [a, b, , d] = corners;
  const [w, h] = [element.offsetWidth, element.offsetHeight];
  const square = Math.abs(a[1] - b[1]) < 0.6 && Math.abs(a[0] - d[0]) < 0.6 && Math.abs(b[0] - a[0] - w) < 2.5;
  element.style.transform = square ? `translate(${Math.round(a[0])}px,${Math.round(a[1])}px)` : fit(w, h, corners);
}
