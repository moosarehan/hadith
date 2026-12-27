import type { Theme } from "@/lib/preferences";
import type { Tone } from "@/scene/tiles";

/**
 * The tile colours of tokens.css, as they have to be painted: the lights and the tone mapping wash
 * the porcelain out, so it is mixed a little darker here and looks right on the screen.
 */
export const PALETTES = {
  light: { emerald: "#0d6a52", jade: "#279070", ink: "#15304a", porcelain: "#e9eeec", shadow: 0.34, key: 1.7 },
  night: { emerald: "#147358", jade: "#33a082", ink: "#1f4466", porcelain: "#aab8b3", shadow: 0.6, key: 1.15 },
} as const satisfies Record<Theme, Record<Tone, string> & { shadow: number; key: number }>;

export type Palette = (typeof PALETTES)[Theme];
