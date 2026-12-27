"use client";

import { Environment } from "@react-three/drei/core/Environment";
import { Lightformer } from "@react-three/drei/core/Lightformer";
import { PerformanceMonitor } from "@react-three/drei/core/PerformanceMonitor";
import { Canvas, useThree } from "@react-three/fiber";
import { useCallback, useEffect, useRef, useState } from "react";
import { NeutralToneMapping } from "three";

import type { Theme } from "@/lib/preferences";
import { FIELD_OF_VIEW } from "@/scene/camera";
import { Mosaic } from "@/scene/Mosaic";
import { PALETTES } from "@/scene/palette";
import { prepareReflections, type Reflections } from "@/scene/reflections";
import { useScene } from "@/scene/sceneStore";
import { WorkingStar } from "@/scene/WorkingStar";

const REFLECTION_SIZE = 128;
const MAX_DPR = { normal: 1.75, low: 1.25 } as const;

/** Phones and small computers draw fewer pixels from the start. */
function isLowPower(): boolean {
  const { deviceMemory } = navigator as Navigator & { deviceMemory?: number };
  return window.matchMedia("(pointer: coarse)").matches || (deviceMemory ?? 8) <= 4 || navigator.hardwareConcurrency <= 4;
}

/**
 * Has the graphics card prepare everything beside the page, and only then lets the first frame be
 * drawn. Drawing earlier would stop the page until the last shader is ready.
 */
function FirstFrame({ started, onCompiled }: { started: boolean; onCompiled: () => void }) {
  const { gl, scene, camera, invalidate } = useThree();
  const reflections = useRef<Reflections | null>(null);
  useEffect(() => {
    let stopped = false;
    const prepared = prepareReflections(gl, camera, REFLECTION_SIZE);
    reflections.current = prepared;
    scene.environment = prepared.texture;
    void Promise.all([prepared.ready, gl.compileAsync(scene, camera)]).then(() => {
      if (!stopped) onCompiled();
    });
    return () => {
      stopped = true;
      prepared.dispose();
    };
  }, [gl, scene, camera, onCompiled]);
  useEffect(() => {
    if (!started) return;
    invalidate();
    // One frame to draw it, one more until it is on the screen.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
        reflections.current?.dispose();
        useScene.getState().setReady(true);
      });
    });
    return () => {
      cancelAnimationFrame(frame);
      useScene.getState().setReady(false);
    };
  }, [started, invalidate]);
  return null;
}

/** Three soft lights that are only seen as reflections in the glaze. */
function Surroundings() {
  return (
    <Environment resolution={REFLECTION_SIZE} frames={1} environmentIntensity={0.7}>
      <Lightformer form="rect" color="#ffffff" intensity={3.4} position={[-3, 3, 5]} scale={[5, 2.5, 1]} target={[0, 0, 0]} />
      <Lightformer form="rect" color="#e9fff6" intensity={1.8} position={[3.5, -2, 5]} scale={[2, 5, 1]} target={[0, 0, 0]} />
      <Lightformer form="rect" color="#9fc0ff" intensity={1} position={[0, -6, 2]} scale={[9, 2, 1]} target={[0, 0, 0]} />
    </Environment>
  );
}

/** Reads what the renderer did, for the speed checks described in the README. */
function Report() {
  const gl = useThree((three) => three.gl);
  useEffect(() => {
    gl.domElement.dataset.renderer = "three";
    const read = () => {
      const { calls, triangles } = gl.info.render;
      const { geometries, textures } = gl.info.memory;
      gl.domElement.dataset.report = JSON.stringify({ calls, triangles, geometries, textures });
    };
    gl.domElement.addEventListener("scene:report", read);
    return () => gl.domElement.removeEventListener("scene:report", read);
  }, [gl]);
  return null;
}

export default function SceneCanvas({ theme, shown }: { theme: Theme; shown: boolean }) {
  const palette = PALETTES[theme];
  const [maxDpr, setMaxDpr] = useState<number>(() => (isLowPower() ? MAX_DPR.low : MAX_DPR.normal));
  const [hidden, setHidden] = useState(false);
  const [compiled, setCompiled] = useState(false);
  const onCompiled = useCallback(() => setCompiled(true), []);
  // The first frame is the heaviest. If nobody can see the scene, it must not hold up the page.
  const [started, setStarted] = useState(false);
  if (compiled && shown && !started) setStarted(true);
  const state = useScene((store) => store.state);

  useEffect(() => {
    const update = () => setHidden(document.visibilityState === "hidden");
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);

  return (
    <Canvas
      aria-hidden
      tabIndex={-1}
      frameloop={shown && !hidden && started ? "demand" : "never"}
      dpr={[1, maxDpr]}
      camera={{ fov: FIELD_OF_VIEW, near: 0.5, far: 80, position: [0, 0, 16] }}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance", toneMapping: NeutralToneMapping }}
      onCreated={({ gl }) => {
        gl.domElement.addEventListener("webglcontextlost", (event) => {
          event.preventDefault();
          useScene.getState().fail();
        });
      }}
    >
      <PerformanceMonitor ms={250} iterations={6} onDecline={() => setMaxDpr(1)} />
      <hemisphereLight args={["#ffffff", "#5d6f68", 1.05]} position={[0, 0, 1]} />
      <directionalLight position={[-4, 5, 7]} intensity={palette.key} />
      {started ? <Surroundings /> : null}
      <Mosaic palette={palette} visible={state === "hero"} />
      <WorkingStar palette={palette} visible={state === "working"} />
      <FirstFrame started={started} onCompiled={onCompiled} />
      <Report />
    </Canvas>
  );
}
