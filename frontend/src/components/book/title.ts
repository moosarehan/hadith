import { COLLECTIONS } from "@/lib/collections";
import { BOOKS } from "@/scene/papers";
import type { Volume } from "@/scene/book";

/** The real family names behind the font variables of the page. */
const family = (variable: string) => getComputedStyle(document.documentElement).getPropertyValue(variable).trim() || "serif";

/** The paper label on each volume, ruled like everything else. */
function title(name: string, [upper, lower]: readonly [string, string], arabic: string, latin: string): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = 630;
  canvas.height = 840;
  const g = canvas.getContext("2d");
  if (!g) return canvas;
  g.fillStyle = "#f8f7f4";
  g.fillRect(0, 0, 630, 840);
  for (const [inset, width, colour] of [[26, 3, "#161514"], [38, 8, "#161514"], [50, 3, "#a3231c"]] as const) {
    g.strokeStyle = colour;
    g.lineWidth = width;
    g.strokeRect(inset, inset, 630 - 2 * inset, 840 - 2 * inset);
  }
  g.fillStyle = "#161514";
  g.textAlign = "center";
  g.direction = "rtl";
  g.font = `132px ${arabic}`;
  g.fillText(upper, 315, 300);
  g.fillText(lower, 315, 478);
  g.fillStyle = "#a3231c";
  g.beginPath();
  g.arc(315, 590, 9, 0, 7);
  g.fill();
  g.lineWidth = 5;
  g.strokeStyle = "#161514";
  g.beginPath();
  g.arc(315, 590, 24, 0, 7);
  g.stroke();
  g.fillStyle = "#161514";
  g.direction = "ltr";
  g.font = `700 54px ${latin}`;
  g.fillText(name, 315, 716, 510);
  return canvas;
}

/** The six volumes: how thick each one is, its paper and its title. */
export async function sixVolumes(): Promise<Volume[]> {
  const [arabic, latin] = [family("--font-amiri"), family("--font-gentium")];
  await Promise.all([document.fonts.load(`132px ${arabic}`, "صحيح"), document.fonts.load(`700 54px ${latin}`, "S")]).catch(() => {});
  await new Promise<unknown>((resolve) => (window.requestIdleCallback ?? setTimeout)(resolve));
  return COLLECTIONS.map(({ id, name, count }) => {
    const { seed, paper, comb, ar } = BOOKS[id];
    return { n: count, seed, paper, comb, label: title(name, ar, arabic, latin) };
  });
}
