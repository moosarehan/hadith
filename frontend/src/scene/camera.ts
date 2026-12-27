import { PerspectiveCamera } from "three";

export const FIELD_OF_VIEW = 30;

/** Puts the camera so far away that a square of side `extent` fits, leaning back by `pitch`. */
export function lookAtSquare(camera: PerspectiveCamera, extent: number, pitch: number, width: number, height: number): void {
  const distance = extent / 2 / Math.tan((FIELD_OF_VIEW / 2) * (Math.PI / 180)) / Math.min(1, width / height);
  camera.position.set(0, -Math.sin(pitch) * distance, Math.cos(pitch) * distance);
  camera.lookAt(0, 0, 0);
}

/** Moves `value` towards `target` at a rate that does not depend on the frame rate. */
export const follow = (value: number, target: number, speed: number, delta: number) =>
  value + (target - value) * (1 - Math.exp(-speed * delta));
