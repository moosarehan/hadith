import { CENTRE, PIECES } from "@/scene/starGeometry";
import type { StarState } from "@/scene/starStates";

const SEARCH_LIFT = 0.2;
const SEARCH_SPREAD = 0.22;
/** Seconds between two pieces that come back to their places. */
const RETURN_GAP = 0.17;
/** The place that stays open when nothing was found. */
export const OPEN_PLACE = 1;
export const LIGHT_PASS_SECONDS = 0.9;

export interface StarTargets {
  lift: Float32Array;
  spread: Float32Array;
  centreTurn: number;
  /** From 0 to 1 while the light passes over the star, otherwise -1. */
  light: number;
  /** How quickly the pieces follow. */
  speed: number;
}

export const createStarTargets = (): StarTargets => ({
  lift: new Float32Array(PIECES),
  spread: new Float32Array(PIECES),
  centreTurn: 0,
  light: -1,
  speed: 9,
});

/**
 * Where the pieces belong, for a state that began `seconds` ago. Each state has one resting
 * position: nothing here moves on by itself, only the next event from the backend changes it.
 */
export function starTargets(out: StarTargets, state: StarState, seconds: number): StarTargets {
  out.speed = state === "error" ? 4 : 9;
  out.centreTurn = state === "verifying" || state === "done" ? Math.PI / 4 : 0;
  out.light = state === "done" && seconds < LIGHT_PASS_SECONDS ? seconds / LIGHT_PASS_SECONDS : -1;
  for (let index = 0; index < PIECES; index++) {
    const outer = index !== CENTRE;
    const away = outer && (state === "searching" || (state === "checking" && seconds < (index + 1) * RETURN_GAP));
    const open = state === "notFound" && index === OPEN_PLACE;
    out.lift[index] = away ? SEARCH_LIFT : open ? 0.12 : 0;
    out.spread[index] = away ? SEARCH_SPREAD : open ? 0.36 : 0;
  }
  return out;
}

/** True while a state still has something to show even when every piece has caught up. */
export const starIsBusy = (state: StarState, seconds: number) =>
  (state === "checking" && seconds < PIECES * RETURN_GAP) || (state === "done" && seconds < LIGHT_PASS_SECONDS + 0.1);
