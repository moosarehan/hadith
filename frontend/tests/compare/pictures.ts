import pixelmatch from "pixelmatch";
import { PNG } from "pngjs";
import sharp from "sharp";

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Paints a part of a picture in one colour, so that it is left out of the comparison. */
export function cover(picture: PNG, { x, y, width, height }: Box) {
  const [x0, y0] = [Math.max(0, Math.floor(x)), Math.max(0, Math.floor(y))];
  const [x1, y1] = [Math.min(picture.width, Math.ceil(x + width)), Math.min(picture.height, Math.ceil(y + height))];
  for (let row = y0; row < y1; row++) for (let column = x0; column < x1; column++) picture.data.set([255, 0, 255, 255], (row * picture.width + column) * 4);
}

/** The share of pixels that differ, in percent. Edges of letters count too. */
export function difference(first: Buffer, second: Buffer, covered: readonly Box[] = []): { percent: number; pixels: number; count: number; picture: Buffer } {
  const [a, b] = [PNG.sync.read(first), PNG.sync.read(second)];
  const [width, height] = [Math.max(a.width, b.width), Math.max(a.height, b.height)];
  const [left, right] = [a, b].map((source) => {
    const whole = new PNG({ width, height });
    PNG.bitblt(source, whole, 0, 0, source.width, source.height, 0, 0);
    for (const box of covered) cover(whole, box);
    return whole;
  }) as [PNG, PNG];
  const picture = new PNG({ width, height });
  const count = pixelmatch(left.data, right.data, picture.data, width, height, { threshold: 0.1, includeAA: true });
  return { percent: (count / (width * height)) * 100, pixels: width * height, count, picture: PNG.sync.write(picture) };
}

/** Writes prototype, site and difference beside each other into one file that is small enough to keep. */
export const save = (file: string, pictures: readonly Buffer[]) => sharp(beside(pictures)).jpeg({ quality: 82 }).toFile(file);

/** Prototype, site and difference beside each other in one picture. */
export function beside(pictures: readonly Buffer[]): Buffer {
  const parts = pictures.map((picture) => PNG.sync.read(picture));
  const width = parts.reduce((sum, part) => sum + part.width + 8, -8);
  const whole = new PNG({ width, height: Math.max(...parts.map((part) => part.height)) });
  let x = 0;
  for (const part of parts) {
    PNG.bitblt(part, whole, 0, 0, part.width, part.height, x, 0);
    x += part.width + 8;
  }
  return PNG.sync.write(whole);
}
