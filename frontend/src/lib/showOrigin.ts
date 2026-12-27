/** Draws a thin frame that travels from a citation to its hadith, so it is clear where it came from. */
export function showOrigin(from: DOMRect, to: DOMRect) {
  if (to.width === 0 || to.height === 0 || typeof Element.prototype.animate !== "function") return;
  const frame = document.createElement("div");
  frame.setAttribute("aria-hidden", "true");
  Object.assign(frame.style, {
    position: "fixed",
    zIndex: "40",
    pointerEvents: "none",
    left: `${to.left}px`,
    top: `${to.top}px`,
    width: `${to.width}px`,
    height: `${to.height}px`,
    border: "2px solid var(--focus)",
    borderRadius: "var(--radius)",
    transformOrigin: "0 0",
  });
  document.body.append(frame);
  const start = `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`;
  const movement = frame.animate(
    [
      { transform: start, opacity: 0.9 },
      { transform: "none", opacity: 0.6, offset: 0.8 },
      { transform: "none", opacity: 0 },
    ],
    { duration: 320, easing: "cubic-bezier(0.2, 0, 0, 1)" },
  );
  const remove = () => frame.remove();
  movement.finished.then(remove, remove);
}
