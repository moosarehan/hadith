"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";
import { Mosaic } from "@/scene/fallback/Mosaic";
import { useSceneSlot } from "@/scene/SceneHost";

/**
 * The tiled star. It is drawn at once, and the 3D one takes over when it is ready. A page with
 * `loads={false}` shows the 3D one only when it is already running, and downloads no 3D code.
 */
export function HeroArt({ className, loads = true }: { className?: string; loads?: boolean }) {
  const [element, setElement] = useState<HTMLDivElement | null>(null);
  const live = useSceneSlot("hero", element, "hero", { loads, priority: 2 });
  return (
    <div
      ref={setElement}
      data-hero={live ? "3d" : "drawn"}
      // A drag that starts here tilts the 3D wall. Up and down still scrolls the page on a phone.
      data-scene-host
      aria-hidden
      className={cn("relative aspect-square touch-pan-y select-none", live && "cursor-grab active:cursor-grabbing", className)}
    >
      <Mosaic className={cn("size-full transition-opacity delay-150 duration-300", live && "opacity-0")} />
    </div>
  );
}
