import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync("src/styles/tokens.css", "utf8");

function block(start: string): Record<string, string> {
  const body = css.slice(css.indexOf(start));
  const inner = body.slice(body.indexOf("{") + 1, body.indexOf("}"));
  return Object.fromEntries([...inner.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((match) => [match[1], match[2]?.trim()]));
}

const base = block(":root {");
const themes = { light: { ...base, ...block('[data-theme="light"]') }, night: { ...base, ...block('[data-theme="night"]') } };

function colour(theme: Record<string, string>, name: string): string {
  const value = theme[name];
  if (!value) throw new Error(`no colour named ${name}`);
  const reference = /^var\(--([\w-]+)\)$/.exec(value)?.[1];
  return reference ? colour(theme, reference) : value;
}

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16) / 255);
  const [r, g, b] = channels.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (light + 0.05) / (dark + 0.05);
}

const TEXT_PAIRS = [
  ["text", "page"], ["text", "surface"], ["text", "surface-sunk"], ["text", "highlight"],
  ["text-muted", "page"], ["text-muted", "surface"], ["text-muted", "surface-sunk"],
  ["link", "page"], ["link", "surface"], ["link", "surface-sunk"], ["link", "highlight"],
  ["on-primary", "primary"], ["on-primary", "primary-hover"],
  ["danger", "page"], ["danger", "surface"], ["on-danger", "danger"],
  ["caution", "page"], ["caution", "surface"], ["caution", "caution-soft"],
] as const;

const SHAPE_PAIRS = [
  ["control-border", "page"], ["control-border", "surface"], ["control-border", "surface-sunk"],
  ["focus", "page"], ["focus", "surface"], ["focus", "surface-sunk"],
] as const;

describe.each(Object.entries(themes))("%s theme", (_, theme) => {
  it.each(TEXT_PAIRS)("%s on %s is readable", (front, back) => {
    expect(contrast(colour(theme, front), colour(theme, back))).toBeGreaterThanOrEqual(4.5);
  });
  it.each(SHAPE_PAIRS)("%s can be seen on %s", (front, back) => {
    expect(contrast(colour(theme, front), colour(theme, back))).toBeGreaterThanOrEqual(3);
  });
});
