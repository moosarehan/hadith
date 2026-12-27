"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { Color, type InstancedMesh, MeshBasicMaterial, MeshPhysicalMaterial, Object3D, type Group, PerspectiveCamera, Plane, Raycaster, Vector2, Vector3 } from "three";

import { follow, lookAtSquare } from "@/scene/camera";
import { centrePieceGeometry, crossGeometry, outerPieceGeometry, SHADOW_PLANE, shadowTexture, starGeometry, THICKNESS } from "@/scene/geometry";
import type { Palette } from "@/scene/palette";
import { activeSlot, useScene } from "@/scene/sceneStore";
import { pieceAngle, POINTS } from "@/scene/starGeometry";
import { EXTENT, TILES, type Tile } from "@/scene/tiles";

const STARS = TILES.filter((tile) => tile.shape === "star");
const CROSSES = TILES.filter((tile) => tile.shape === "cross");
/** How long the mosaic takes to lean back into its place after it has appeared. */
const SETTLE_SECONDS = 1.6;
const PITCH = 0.52;
const TURN = 0.1;
const REACH = 1.9;
const RISE = 0.42;
const MAX_TILT = (12 * Math.PI) / 180;

const PIECE_PLACES = Array.from({ length: POINTS }, (_, index) => {
  const angle = pieceAngle(index);
  return { x: Math.cos(angle) * 0.72, y: Math.sin(angle) * 0.72, turn: angle - Math.PI / 2 };
});

/** What one frame needs to place a tile. It is made once and changed in place. */
interface Frame {
  dummy: Object3D;
  lift: Float32Array;
  hoverX: number;
  hoverY: number;
  age: number;
  delta: number;
  /** Something has not reached its place yet, so another frame is needed. */
  moving: boolean;
}

const clamp01 = (value: number) => Math.min(1, Math.max(0, value));
const easeOut = (t: number) => 1 - (1 - t) ** 3;

/** Puts `frame.dummy` where the tile in `slot` stands now. */
function place(frame: Frame, slot: number, x: number, y: number, ring: number): void {
  const near = Math.max(0, 1 - Math.hypot(frame.hoverX - x, frame.hoverY - y) / REACH);
  const target = near * near * RISE;
  const lift = follow(frame.lift[slot] ?? 0, target, 11, frame.delta);
  frame.lift[slot] = lift;
  if (Math.abs(lift - target) > 0.002) frame.moving = true;
  // One wave runs from the middle outwards while the wall leans back.
  const wave = Math.sin(clamp01((frame.age - 0.25 - ring * 0.11) / 0.7) * Math.PI) * 0.34;
  frame.dummy.position.set(x, y, lift + wave);
  frame.dummy.rotation.set((y - frame.hoverY) * lift * 0.22, -(x - frame.hoverX) * lift * 0.22, 0);
}

function placeTiles(frame: Frame, mesh: InstancedMesh | null, tiles: readonly Tile[], offset: number): void {
  if (!mesh) return;
  for (let index = 0; index < tiles.length; index++) {
    const tile = tiles[index] as Tile;
    place(frame, offset + index, tile.x, tile.y, tile.ring);
    frame.dummy.updateMatrix();
    mesh.setMatrixAt(index, frame.dummy.matrix);
  }
  mesh.instanceMatrix.needsUpdate = true;
}

/** What the pointer does, in canvas coordinates from -1 to 1. */
function usePointer() {
  const canvas = useThree((three) => three.gl.domElement);
  const invalidate = useThree((three) => three.invalidate);
  const pointer = useRef({ x: 0, y: 0, inside: false, dragging: false, startX: 0, startY: 0, dragX: 0, dragY: 0 });
  useEffect(() => {
    const state = pointer.current;
    const move = (event: PointerEvent) => {
      const box = canvas.getBoundingClientRect();
      if (box.width === 0) return;
      const inside = state.inside;
      state.x = ((event.clientX - box.left) / box.width) * 2 - 1;
      state.y = -(((event.clientY - box.top) / box.height) * 2 - 1);
      state.inside = Math.abs(state.x) <= 1 && Math.abs(state.y) <= 1;
      if (state.dragging) {
        state.dragX = Math.max(-1, Math.min(1, (event.clientX - state.startX) / 200));
        state.dragY = Math.max(-1, Math.min(1, (event.clientY - state.startY) / 200));
      }
      if (state.inside || inside || state.dragging) invalidate();
    };
    const down = (event: PointerEvent) => {
      // Fields, buttons and links keep their normal behaviour.
      if (!(event.target instanceof Element) || !event.target.closest("[data-scene-host]")) return;
      state.startX = event.clientX;
      state.startY = event.clientY;
      state.dragging = true;
    };
    const up = (event: PointerEvent) => {
      state.dragging = false;
      state.dragX = state.dragY = 0;
      if (event.pointerType !== "mouse") state.inside = false;
      invalidate();
    };
    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("pointerdown", down, { passive: true });
    window.addEventListener("pointerup", up, { passive: true });
    window.addEventListener("pointercancel", up, { passive: true });
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerdown", down);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      state.dragging = state.inside = false;
    };
  }, [canvas, invalidate]);
  return pointer;
}

function useParts(palette: Palette) {
  const parts = useMemo(() => {
    const glaze = (color: string) => new MeshPhysicalMaterial({ color, roughness: 0.4, clearcoat: 1, clearcoatRoughness: 0.16 });
    const shadow = shadowTexture();
    return {
      geometries: { star: starGeometry(), cross: crossGeometry(), outer: outerPieceGeometry(), centre: centrePieceGeometry() },
      // White, and each tile gets its own colour.
      tiles: glaze("#ffffff"),
      outer: glaze(palette.emerald),
      centre: glaze(palette.porcelain),
      shadow: new MeshBasicMaterial({ map: shadow, transparent: true, depthWrite: false, opacity: palette.shadow }),
      texture: shadow,
    };
  }, [palette]);
  useEffect(
    () => () => {
      Object.values(parts.geometries).forEach((geometry) => geometry.dispose());
      [parts.tiles, parts.outer, parts.centre, parts.shadow, parts.texture].forEach((item) => item.dispose());
    },
    [parts],
  );
  return parts;
}

/**
 * The tiled star of the start page. It appears flat, exactly over the drawn one, and leans back into
 * depth. Tiles near the pointer rise, and dragging tilts the whole wall. At rest nothing is drawn.
 */
export function Mosaic({ palette, visible }: { palette: Palette; visible: boolean }) {
  const parts = useParts(palette);
  const pointer = usePointer();
  const invalidate = useThree((three) => three.invalidate);
  const group = useRef<Group>(null);
  const stars = useRef<InstancedMesh>(null);
  const crosses = useRef<InstancedMesh>(null);
  const outers = useRef<InstancedMesh>(null);
  const centre = useRef<Object3D>(null);
  const motion = useRef({ born: 0, tiltX: 0, tiltY: 0 });
  const frameState = useRef<Frame>({ dummy: new Object3D(), lift: new Float32Array(TILES.length + POINTS + 1), hoverX: 99, hoverY: 99, age: 0, delta: 0, moving: false });
  const tools = useRef({ ray: new Raycaster(), ndc: new Vector2(), plane: new Plane(new Vector3(0, 0, 1), -THICKNESS), point: new Vector3() });

  useEffect(() => {
    const color = new Color();
    for (const [mesh, tiles] of [[stars.current, STARS], [crosses.current, CROSSES]] as const) {
      tiles.forEach((tile, index) => mesh?.setColorAt(index, color.set(palette[tile.tone])));
      if (mesh?.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    invalidate();
  }, [palette, parts, invalidate]);

  // In a new place it is laid flat again and leans back, over the drawn one it replaces.
  const element = useScene((store) => activeSlot(store.slots)?.element);
  useEffect(() => {
    motion.current.born = 0;
    invalidate();
  }, [element, invalidate]);

  useFrame(({ camera, size }, rawDelta) => {
    if (!visible || !group.current || !(camera instanceof PerspectiveCamera)) return;
    const state = motion.current;
    const frame = frameState.current;
    const { ray, ndc, plane, point } = tools.current;
    frame.delta = Math.min(rawDelta, 0.05);
    state.born ||= performance.now();
    const age = (performance.now() - state.born) / 1000;
    const settled = easeOut(clamp01(age / SETTLE_SECONDS));
    frame.age = age;
    frame.moving = age < SETTLE_SECONDS + 0.6;

    // It steps back a little as it leans and turns, so that no corner or shadow is cut off.
    lookAtSquare(camera, EXTENT * (1 + 0.14 * settled), PITCH * settled, size.width, size.height);
    const { x, y, inside, dragX, dragY } = pointer.current;
    const towardsY = dragX * MAX_TILT + (inside ? x * 0.05 : 0);
    const towardsX = dragY * MAX_TILT - (inside ? y * 0.05 : 0);
    state.tiltY = follow(state.tiltY, towardsY, 9, frame.delta);
    state.tiltX = follow(state.tiltX, towardsX, 9, frame.delta);
    if (Math.abs(state.tiltY - towardsY) > 0.001 || Math.abs(state.tiltX - towardsX) > 0.001) frame.moving = true;
    group.current.rotation.set(state.tiltX, state.tiltY, TURN * settled);
    group.current.updateMatrixWorld();

    frame.hoverX = frame.hoverY = 99;
    if (inside && age > SETTLE_SECONDS) {
      ray.setFromCamera(ndc.set(x, y), camera);
      if (ray.ray.intersectPlane(plane, point)) {
        group.current.worldToLocal(point);
        frame.hoverX = point.x;
        frame.hoverY = point.y;
      }
    }

    placeTiles(frame, stars.current, STARS, 0);
    placeTiles(frame, crosses.current, CROSSES, STARS.length);
    for (let index = 0; index < POINTS; index++) {
      const piece = PIECE_PLACES[index] as (typeof PIECE_PLACES)[number];
      place(frame, TILES.length + index, piece.x, piece.y, 0);
      frame.dummy.position.x -= piece.x;
      frame.dummy.position.y -= piece.y;
      frame.dummy.rotation.z = piece.turn;
      frame.dummy.updateMatrix();
      outers.current?.setMatrixAt(index, frame.dummy.matrix);
    }
    if (outers.current) outers.current.instanceMatrix.needsUpdate = true;
    place(frame, TILES.length + POINTS, 0, 0, 0);
    centre.current?.position.copy(frame.dummy.position);
    centre.current?.rotation.copy(frame.dummy.rotation);

    if (frame.moving) invalidate();
  });

  return (
    <group ref={group} visible={visible}>
      <mesh position={[0.16, -0.3, -0.04]} material={parts.shadow}>
        <planeGeometry args={[SHADOW_PLANE, SHADOW_PLANE]} />
      </mesh>
      <instancedMesh ref={stars} args={[parts.geometries.star, parts.tiles, STARS.length]} frustumCulled={false} />
      <instancedMesh ref={crosses} args={[parts.geometries.cross, parts.tiles, CROSSES.length]} frustumCulled={false} />
      <instancedMesh ref={outers} args={[parts.geometries.outer, parts.outer, POINTS]} frustumCulled={false} />
      <mesh ref={centre} geometry={parts.geometries.centre} material={parts.centre} />
    </group>
  );
}
