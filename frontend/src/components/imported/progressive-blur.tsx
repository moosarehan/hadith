// Based on "Progressive Blur" by Magic UI. See THIRD_PARTY.md for what was changed.
import { cn } from "@/lib/utils";

const LEVELS = [0.5, 1.5, 4] as const;

/** Text fades out of focus where it slides under the question bar. It never covers readable text. */
export function ProgressiveBlur({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("pointer-events-none absolute inset-x-0", className)}>
      {LEVELS.map((level, index) => {
        const mask = `linear-gradient(transparent ${index * 25}%, #000 ${(index + 1) * 25}%)`;
        return (
          <div
            key={level}
            className="absolute inset-0"
            style={{ backdropFilter: `blur(${level}px)`, WebkitBackdropFilter: `blur(${level}px)`, maskImage: mask, WebkitMaskImage: mask }}
          />
        );
      })}
      <div className="absolute inset-0 bg-linear-to-b from-transparent to-page" />
    </div>
  );
}
