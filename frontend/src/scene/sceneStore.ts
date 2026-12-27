import { create } from "zustand";

import type { StarState } from "@/scene/starStates";

/** `hero`: the mosaic of the start page. `working`: the star that shows what the backend is doing. */
export type SceneState = "hero" | "working";

/** A place on the page where the one canvas can stand. */
export interface Slot {
  id: string;
  element: HTMLElement;
  state: SceneState;
  /** False when a page may show the canvas if it already runs, but must not download it. */
  loads: boolean;
  /** The slot with the highest number gets the canvas. */
  priority: number;
}

interface SceneStore {
  state: SceneState;
  star: StarState;
  /** The canvas has drawn its first frame. */
  ready: boolean;
  /** WebGL is missing or was lost. The page uses the drawn version from then on. */
  failed: boolean;
  slots: Slot[];
  addSlot: (slot: Slot) => void;
  removeSlot: (id: string) => void;
  setState: (state: SceneState) => void;
  setStar: (star: StarState) => void;
  setReady: (ready: boolean) => void;
  fail: () => void;
}

export const useScene = create<SceneStore>((set) => ({
  state: "hero",
  star: "rest",
  ready: false,
  failed: false,
  slots: [],
  addSlot: (slot) => set(({ slots }) => ({ slots: [...slots.filter(({ id }) => id !== slot.id), slot] })),
  removeSlot: (id) => set(({ slots }) => ({ slots: slots.filter((slot) => slot.id !== id) })),
  setState: (state) => set({ state }),
  setStar: (star) => set({ star }),
  setReady: (ready) => set({ ready }),
  fail: () => set({ failed: true, ready: false }),
}));

export const activeSlot = (slots: readonly Slot[]): Slot | undefined =>
  slots.reduce<Slot | undefined>((best, slot) => (!best || slot.priority >= best.priority ? slot : best), undefined);
