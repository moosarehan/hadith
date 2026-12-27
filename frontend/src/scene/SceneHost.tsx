"use client";

import { useEffect, useLayoutEffect, useState, type ComponentType } from "react";
import { createPortal } from "react-dom";

import { usePreferences, useReducedMotion } from "@/components/layout/Preferences";
import type { Theme } from "@/lib/preferences";
import { activeSlot, useScene, type SceneState } from "@/scene/sceneStore";

type SceneCanvas = ComponentType<{ theme: Theme; shown: boolean }>;

export function hasWebGL(): boolean {
  try {
    const context = document.createElement("canvas").getContext("webgl2");
    context?.getExtension("WEBGL_lose_context")?.loseContext();
    return context !== null;
  } catch {
    return false;
  }
}

/** The element the canvas is drawn into. It is moved between pages and never drawn again. */
function createHolder(): HTMLDivElement | null {
  if (typeof document === "undefined") return null;
  const holder = document.createElement("div");
  holder.className = "pointer-events-none absolute inset-0 transition-opacity duration-500 data-[shown=false]:invisible data-[shown=false]:opacity-0";
  holder.setAttribute("aria-hidden", "true");
  return holder;
}

/**
 * Holds the one canvas of the whole site. It stays alive between pages and stands inside whatever
 * place the current page has for it, so it scrolls with the page. The 3D code is downloaded only
 * when a page asks for it.
 */
export function SceneHost() {
  const { theme } = usePreferences();
  const reducedMotion = useReducedMotion();
  const slot = useScene((store) => activeSlot(store.slots));
  const ready = useScene((store) => store.ready);
  const failed = useScene((store) => store.failed);
  const [Canvas, setCanvas] = useState<SceneCanvas | null>(null);
  const [holder] = useState(createHolder);
  const allowed = !reducedMotion && !failed;
  const shouldLoad = allowed && Boolean(slot?.loads) && !Canvas;

  useEffect(() => {
    if (!shouldLoad) return;
    let stopped = false;
    // Two frames later the page itself is on the screen.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
        if (!hasWebGL()) {
          useScene.getState().fail();
          return;
        }
        import("@/scene/Canvas").then(
          (scene) => {
            if (!stopped) setCanvas(() => scene.default);
          },
          () => useScene.getState().fail(),
        );
      });
    });
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
    };
  }, [shouldLoad]);

  const element = slot?.element;
  const state = slot?.state;
  useEffect(() => {
    if (state) useScene.getState().setState(state);
  }, [element, state]);

  useLayoutEffect(() => {
    if (!element || !holder) return;
    element.appendChild(holder);
    return () => holder.remove();
  }, [element, holder]);

  useLayoutEffect(() => {
    if (!holder) return;
    holder.dataset.scene = state ?? "away";
    holder.dataset.shown = String(ready && slot !== undefined);
  }, [holder, state, ready, slot]);

  if (!Canvas || !allowed || !holder) return null;
  return createPortal(<Canvas theme={theme} shown={slot !== undefined} />, holder);
}

/** Marks an element as a place for the canvas. Returns true while the canvas stands there. */
export function useSceneSlot(
  id: string,
  element: HTMLElement | null,
  state: SceneState,
  { loads = true, priority = 1, enabled = true }: { loads?: boolean; priority?: number; enabled?: boolean } = {},
): boolean {
  const addSlot = useScene((store) => store.addSlot);
  const removeSlot = useScene((store) => store.removeSlot);
  useEffect(() => {
    if (!element || !enabled) return;
    addSlot({ id, element, state, loads, priority });
    return () => removeSlot(id);
  }, [id, element, state, loads, priority, enabled, addSlot, removeSlot]);
  return useScene((store) => store.ready && !store.failed && activeSlot(store.slots)?.id === id);
}
