import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      data-slot="input"
      className={cn(
        "min-h-12 w-full min-w-0 rounded-control border border-control bg-surface px-3 py-1.5 text-text text-ellipsis transition-colors placeholder:text-muted focus:border-focus",
        "aria-invalid:border-danger aria-invalid:border-2 disabled:opacity-60",
        className,
      )}
      {...props}
    />
  );
}
