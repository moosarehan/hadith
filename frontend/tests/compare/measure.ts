import type { Page } from "@playwright/test";

/** One piece of visible text: how it is set and where it stands. */
export interface Words {
  text: string;
  x: number;
  y: number;
  width: number;
  height: number;
  style: Record<string, string>;
}

const PROPERTIES = ["fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing", "color", "textAlign", "direction", "textDecorationLine", "textIndent", "wordSpacing", "textTransform"];

/** Every visible text inside `root`, with its computed style and its place relative to it. */
export async function measure(page: Page, root: string): Promise<Words[]> {
  return page.evaluate(
    ([selector, properties]) => {
      const whole = document.querySelector(selector);
      if (!whole) throw new Error(`nothing matches ${selector}`);
      const origin = selector === "body" ? { x: 0, y: 0 } : whole.getBoundingClientRect();
      const found: Words[] = [];
      interface Words {
        text: string;
        x: number;
        y: number;
        width: number;
        height: number;
        style: Record<string, string>;
      }
      const add = (element: Element, text: string, { x, y, width, height }: DOMRect) => {
        // What only a screen reader says is not part of the picture.
        const unseen = [...element.querySelectorAll(".sr")].map((part) => part.textContent);
        const shown = unseen.reduce((rest, part) => rest.replace(part, ""), text).replace(/\s+/g, " ").trim();
        if (shown === "" || width < 2 || height < 2) return;
        if (selector === "body" && (x >= innerWidth || y >= innerHeight || x + width <= 0 || y + height <= 0)) return;
        if (element.closest(".sr, .hop, script, style, noscript, [data-announce]")) return;
        if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return;
        const computed = getComputedStyle(element) as unknown as Record<string, string>;
        const style = Object.fromEntries(properties.map((name) => [name, computed[name] ?? ""]));
        // A name that keeps its own direction inside a line stands in the line of the element around it.
        const line = getComputedStyle(element.closest(":not(bdi)") ?? element);
        Object.assign(style, { direction: line.direction, textDecorationLine: line.textDecorationLine });
        // The first typeface decides. The names of the stand-ins behind it may differ.
        style.fontFamily = (style.fontFamily ?? "").split(",")[0]?.replaceAll('"', "").trim() ?? "";
        found.push({ text: shown, x: x - origin.x, y: y - origin.y, width, height, style });
      };
      // The prototype marks the words a note rests on, and the site gives a scholar's name its own language.
      // The text around such a mark is one text all the same.
      const ONE = ".tr, .ar, .warn, .label h1, .label h2, .link";
      whole.querySelectorAll(ONE).forEach((element) => add(element, element.textContent, element.getBoundingClientRect()));
      // The words in ink, from their first letter to their last. index.html draws the quotation marks around
      // them in ink, pages.html in the soft colour. The site does what index.html does.
      const letters = document.createRange();
      for (const element of whole.querySelectorAll(".ar b")) {
        const parts: Text[] = [];
        const inside = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
        for (let node = inside.nextNode(); node; node = inside.nextNode()) if (/\p{L}/u.test(node.nodeValue ?? "")) parts.push(node as Text);
        const [start, end] = [parts[0], parts.at(-1)];
        if (!start || !end) continue;
        letters.setStart(start, start.data.search(/\p{L}/u));
        letters.setEnd(end, end.data.length - (/[^\p{L}\p{M}]*$/u.exec(end.data)?.[0].length ?? 0));
        add(start.parentElement ?? element, letters.toString(), letters.getBoundingClientRect());
      }
      const walker = document.createTreeWalker(whole, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (node.parentElement?.closest(ONE)) continue;
        const range = document.createRange();
        const text = node.nodeValue ?? "";
        if (!node.parentElement || text.trim() === "") continue;
        range.setStart(node, text.search(/\S/));
        range.setEnd(node, text.trimEnd().length);
        add(node.parentElement, text, range.getBoundingClientRect());
      }
      whole.querySelectorAll("input").forEach((input) => add(input, input.value || input.placeholder, input.getBoundingClientRect()));
      return found;
    },
    [root, PROPERTIES] as const,
  );
}

/** Boxes, lines and drawings: everything that is not text but has a colour, a border or a size. */
const BOXES = ["header", ".brand .mark", ".go", ".write", ".ruled", ".seg", ".seg i", ".mark", ".head", ".head canvas", ".frame", ".had", ".app", ".note", ".g", ".bath", ".vol", ".stages li", ".drawer li canvas", ".spread", ".leaf", ".lining", ".boxed", ".warn", ".made"];
const LOOKS = ["backgroundColor", "borderTopWidth", "borderBottomWidth", "borderTopColor", "borderBottomColor", "borderTopStyle", "boxShadow", "borderRadius", "opacity", "paddingTop", "paddingBottom", "paddingLeft", "paddingRight", "gap", "filter"];

export async function boxes(page: Page, root: string): Promise<Words[]> {
  return page.evaluate(
    ([selector, kinds, looks]) => {
      const whole = document.querySelector(selector);
      if (!whole) throw new Error(`nothing matches ${selector}`);
      const origin = selector === "body" ? { x: 0, y: 0 } : whole.getBoundingClientRect();
      return kinds.flatMap((kind) =>
        [...whole.querySelectorAll(kind)].flatMap((element) => {
          const { x, y, width, height } = element.getBoundingClientRect();
          if (width < 2 || height < 1 || element.closest(".hop, .sr")) return [];
          if (selector === "body" && (x >= innerWidth || y >= innerHeight || x + width <= 0 || y + height <= 0)) return [];
          if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return [];
          const computed = getComputedStyle(element) as unknown as Record<string, string>;
          return [{ text: kind, x: x - origin.x, y: y - origin.y, width, height, style: Object.fromEntries(looks.map((name) => [name, computed[name] ?? ""])) }];
        }),
      );
    },
    [root, BOXES, LOOKS] as const,
  );
}

/**
 * Pairs every piece of the prototype with the nearest one of the same text on the site, and says in
 * words what differs. Places may differ by one pixel, because both sides round them.
 */
export function differences(prototype: readonly Words[], site: readonly Words[], allowed: (text: string, side: "prototype" | "site") => boolean, moved: (text: string) => boolean = () => false): string[] {
  const left = [...site];
  const problems: string[] = [];
  const name = ({ text, x, y }: Words) => `${text.slice(0, 50)} (${Math.round(x)},${Math.round(y)})`;
  for (const words of prototype) {
    const near = left
      .map((other, index) => ({ other, index, distance: Math.hypot(other.x - words.x, other.y - words.y) }))
      .filter(({ other }) => other.text === words.text)
      .sort((a, b) => a.distance - b.distance)[0];
    if (!near) {
      if (!allowed(words.text, "prototype")) problems.push(`missing: ${name(words)}`);
      continue;
    }
    left.splice(near.index, 1);
    if (allowed(words.text, "site")) continue;
    // pages.html is not set in Urdu, so its serif lines fall back to Amiri there. DESIGN.md 3 gives Urdu to
    // Gulzar, whose letters stand higher in their line. Such a line keeps its place and its colour.
    if (words.style.fontFamily === "Gentium Book Plus" && near.other.style.fontFamily === "Gulzar" && /[\u0600-\u06ff]/.test(words.text)) {
      const middle = near.other.y + near.other.height / 2 - (words.y + words.height / 2);
      if (Math.abs(middle) > 7 || words.style.color !== near.other.style.color) problems.push(`${name(words)}: its middle is ${middle.toFixed(1)} away`);
      continue;
    }
    const parts = (["x", "y", "width", "height"] as const).flatMap((key) => (Math.abs(words[key] - near.other[key]) > 1.01 && !(key === "x" && moved(words.text)) ? [`${key} ${words[key].toFixed(1)} -> ${near.other[key].toFixed(1)}`] : []));
    for (const [key, value] of Object.entries(words.style)) if (near.other.style[key] !== value) parts.push(`${key} ${value} -> ${near.other.style[key]}`);
    if (parts.length > 0) problems.push(`${name(words)}: ${parts.join(", ")}`);
  }
  for (const words of left) if (!allowed(words.text, "site")) problems.push(`extra: ${name(words)}`);
  return problems;
}
