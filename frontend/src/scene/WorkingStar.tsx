"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { type Mesh, MeshPhysicalMaterial, PerspectiveCamera, type PointLight } from "three";

import { follow, lookAtSquare } from "@/scene/camera";
import { centrePieceGeometry, outerPieceGeometry } from "@/scene/geometry";
import type { Palette } from "@/scene/palette";
import { useScene } from "@/scene/sceneStore";
import { CENTRE, PIECES, pieceAngle, POINTS } from "@/scene/starGeometry";
import { createStarTargets, starIsBusy, starTargets } from "@/scene/starMotion";
import type { StarState } from "@/scene/starStates";

const ANGLES = Array.from({ length: POINTS }, (_, index) => pieceAngle(index));
const EXTENT = 2.9;

/**
 * The nine pieces of the star, moved only by what the backend reports. When everything is in its
 * place for the current state, no more frames are drawn.
 */
export function WorkingStar({ palette, visible }: { palette: Palette; visible: boolean }) {
  const invalidate = useThree((three) => three.invalidate);
  const parts = useMemo(() => {
    const glaze = (color: string) => new MeshPhysicalMaterial({ color, roughness: 0.38, clearcoat: 1, clearcoatRoughness: 0.16 });
    return { outer: outerPieceGeometry(), centre: centrePieceGeometry(), green: glaze(palette.emerald), middle: glaze(palette.jade) };
  }, [palette]);
  useEffect(() => () => [parts.outer, parts.centre, parts.green, parts.middle].forEach((item) => item.dispose()), [parts]);
  useEffect(() => useScene.subscribe(() => invalidate()), [invalidate]);

  const meshes = useRef<(Mesh | null)[]>([]);
  const light = useRef<PointLight>(null);
  const motion = useRef({ star: "rest" as StarState, since: 0, turn: 0, lift: new Float32Array(PIECES), spread: new Float32Array(PIECES) });
  const targets = useRef(createStarTargets());

  useFrame(({ camera, size }, rawDelta) => {
    if (!visible || !(camera instanceof PerspectiveCamera)) return;
    const delta = Math.min(rawDelta, 0.05);
    const state = motion.current;
    const { star } = useScene.getState();
    if (state.star !== star) {
      state.star = star;
      state.since = performance.now();
    }
    const seconds = (performance.now() - state.since) / 1000;
    const to = starTargets(targets.current, star, seconds);
    let moving = starIsBusy(star, seconds);
    lookAtSquare(camera, EXTENT, 0.34, size.width, size.height);
    state.turn = follow(state.turn, to.centreTurn, 6, delta);
    if (Math.abs(state.turn - to.centreTurn) > 0.002) moving = true;
    for (let index = 0; index < PIECES; index++) {
      const lift = follow(state.lift[index] ?? 0, to.lift[index] ?? 0, to.speed, delta);
      const spread = follow(state.spread[index] ?? 0, to.spread[index] ?? 0, to.speed, delta);
      state.lift[index] = lift;
      state.spread[index] = spread;
      if (Math.abs(lift - (to.lift[index] ?? 0)) > 0.001) moving = true;
      const mesh = meshes.current[index];
      if (!mesh) continue;
      if (index === CENTRE) {
        // It rises a little, turns, and drops back into its place.
        mesh.position.z = lift + Math.sin((state.turn / (Math.PI / 4)) * Math.PI) * 0.18;
        mesh.rotation.z = -state.turn;
      } else {
        const angle = ANGLES[index] ?? 0;
        mesh.position.set(Math.cos(angle) * spread, Math.sin(angle) * spread, lift);
      }
    }
    if (light.current) {
      light.current.visible = to.light >= 0;
      light.current.position.set(-1.8 + 3.6 * Math.max(0, to.light), 0.6, 1.4);
      light.current.intensity = Math.sin(Math.max(0, to.light) * Math.PI) * 9;
    }
    if (moving) invalidate();
  });

  return (
    <group visible={visible}>
      <pointLight ref={light} color="#ffffff" decay={2} intensity={0} />
      {ANGLES.map((angle, index) => (
        <group key={index}>
          <mesh
            ref={(mesh) => {
              meshes.current[index] = mesh;
            }}
            geometry={parts.outer}
            material={parts.green}
            rotation={[0, 0, angle - Math.PI / 2]}
          />
        </group>
      ))}
      <mesh
        ref={(mesh) => {
          meshes.current[CENTRE] = mesh;
        }}
        geometry={parts.centre}
        material={parts.middle}
      />
    </group>
  );
}
