import { CanvasTexture, ExtrudeGeometry, Shape, SRGBColorSpace } from "three";

import { centrePiece, crossOutline, inset, outerPiece, starOutline, type Point } from "@/scene/starGeometry";
import { EXTENT, JOINT, TILES } from "@/scene/tiles";

export const THICKNESS = 0.16;
const BEVEL = 0.05;

function extrude(points: readonly Point[]) {
  const shape = new Shape();
  points.forEach(([x, y], index) => (index === 0 ? shape.moveTo(x, y) : shape.lineTo(x, y)));
  shape.closePath();
  // The bevel is cut inwards, so the tile keeps the size of its outline and the joints stay even.
  return new ExtrudeGeometry(shape, {
    depth: THICKNESS,
    bevelEnabled: true,
    bevelThickness: BEVEL,
    bevelSize: BEVEL,
    bevelOffset: -BEVEL,
    bevelSegments: 2,
    curveSegments: 1,
  });
}

export const starGeometry = () => extrude(inset(starOutline(), JOINT));
export const crossGeometry = () => extrude(inset(crossOutline(), JOINT));
/** Every outer piece is the same shape turned by 45 degrees, so one geometry is enough. */
export const outerPieceGeometry = () => extrude(outerPiece(0));
export const centrePieceGeometry = () => extrude(centrePiece());

const SHADOW_SIZE = 512;

/** The soft shadow of the whole mosaic, painted once on a small canvas. */
export function shadowTexture(): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SHADOW_SIZE;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("2D drawing is not available");
  const scale = SHADOW_SIZE / (EXTENT + 1.6);
  // Drawn far outside the canvas, so that only the shadow of each shape lands on it.
  const away = SHADOW_SIZE * 2;
  context.shadowColor = "#000";
  context.shadowBlur = 22;
  context.shadowOffsetX = away;
  const draw = (points: readonly Point[], x: number, y: number) => {
    context.beginPath();
    for (const [px, py] of points) context.lineTo((px + x) * scale + SHADOW_SIZE / 2 - away, -(py + y) * scale + SHADOW_SIZE / 2);
    context.fill();
  };
  draw(starOutline(), 0, 0);
  for (const tile of TILES) draw(tile.shape === "star" ? starOutline() : crossOutline(), tile.x, tile.y);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}
export const SHADOW_PLANE = EXTENT + 1.6;
