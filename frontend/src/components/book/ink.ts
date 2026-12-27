import { detectLanguage } from "@/lib/i18n/script";

const clamp = (value: number) => Math.min(1, Math.max(0, value));

/** Letters bleed into the paper, then sharpen. */
export function soak(element: HTMLElement, filter: Element, ms = 850) {
  const [blur, transfer] = filter.children;
  const alpha = transfer?.firstElementChild;
  if (!blur || !alpha) return;
  const start = performance.now();
  element.style.filter = "url(#ink)";
  const step = (now: number) => {
    const k = clamp((now - start) / ms);
    const q = 1 - (1 - k) ** 2;
    if (k >= 1) {
      element.style.filter = "";
      return;
    }
    blur.setAttribute("stdDeviation", `${(1 - q) * 6.5}`);
    alpha.setAttribute("slope", `${1 + (1 - q) * 9}`);
    alpha.setAttribute("intercept", `${-(1 - q) * 3.4}`);
    requestAnimationFrame(step);
  };
  step(start);
}

/** The question leaves the line as loose ink. */
export function lift(input: HTMLInputElement, text: string) {
  const box = input.getBoundingClientRect();
  const pad = 60;
  const [width, height] = [box.width + pad * 2, box.height + pad * 2];
  const density = Math.min(devicePixelRatio, 2);
  const canvas = document.createElement("canvas");
  const ink = canvas.getContext("2d", { willReadFrequently: true });
  if (!ink || box.width === 0) return;
  const language = detectLanguage(text);
  const rtl = language === "ur" || language === "ar";
  const colour = getComputedStyle(document.documentElement).getPropertyValue("--ink");
  canvas.className = "dust";
  canvas.setAttribute("aria-hidden", "true");
  canvas.width = width * density;
  canvas.height = height * density;
  canvas.style.cssText = `left:${box.left - pad}px;top:${box.top - pad}px;width:${width}px;height:${height}px`;
  ink.scale(density, density);
  ink.font = getComputedStyle(input).font;
  ink.fillStyle = colour;
  ink.textBaseline = "middle";
  ink.textAlign = rtl ? "right" : "left";
  ink.fillText(text, rtl ? width - pad : pad, height / 2, box.width);
  const pixels = ink.getImageData(0, 0, canvas.width, canvas.height).data;
  const grains: (readonly [x: number, y: number, a: number, b: number])[] = [];
  const size = density > 1 ? 3 : 2;
  for (let y = 0; y < canvas.height; y += size) {
    for (let x = 0; x < canvas.width; x += size) {
      if ((pixels[(y * canvas.width + x) * 4 + 3] ?? 0) > 110) grains.push([x / density, y / density, Math.random(), Math.random()]);
    }
  }
  document.body.append(canvas);
  const start = performance.now();
  const step = (now: number) => {
    const t = (now - start) / 780;
    if (t >= 1) return canvas.remove();
    ink.clearRect(0, 0, width, height);
    ink.fillStyle = colour;
    for (const [x, y, a, b] of grains) {
      const k = clamp(t * 1.7 - (rtl ? 1 - x / width : x / width) * 0.7);
      if (k >= 1) continue;
      const e = k * k;
      const grain = (size / density) * (1 - k * 0.8);
      ink.globalAlpha = 1 - e;
      ink.fillRect(x + e * (18 + 46 * a), y - e * (8 + 40 * b) + Math.sin(x * 0.09 + k * 5) * 5 * k, grain, grain);
    }
    requestAnimationFrame(step);
  };
  step(start);
}
