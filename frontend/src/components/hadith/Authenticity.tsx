import { CircleCheck, CircleDashed, OctagonX, Scale, TriangleAlert, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";

import type { Hadith } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const LEVELS = {
  sahih_by_collection: { icon: CircleCheck, tone: "plain" },
  sahih: { icon: CircleCheck, tone: "plain" },
  hasan: { icon: CircleCheck, tone: "plain" },
  daif: { icon: TriangleAlert, tone: "caution" },
  disputed: { icon: Scale, tone: "caution" },
  mawdu: { icon: OctagonX, tone: "danger" },
  ungraded: { icon: CircleDashed, tone: "caution" },
} as const satisfies Record<string, { icon: LucideIcon; tone: "plain" | "caution" | "danger" }>;

type Level = keyof typeof LEVELS;
const isLevel = (value: string): value is Level => Object.hasOwn(LEVELS, value);

type Graded = Pick<Hadith, "authenticity" | "authenticity_label">;

/** The label in the reader's language. A level this page does not know keeps the backend's label. */
export function useAuthenticityLabel(): (hadith: Graded) => string {
  const t = useTranslations("authenticity");
  return ({ authenticity, authenticity_label }) => (isLevel(authenticity) ? t(authenticity) : authenticity_label);
}

/** Always words and a symbol together. Colour only supports them. */
export function Authenticity({ hadith, className, as: Tag = "p" }: { hadith: Graded; className?: string; as?: "p" | "span" }) {
  const label = useAuthenticityLabel()(hadith);
  const { icon: Icon, tone } = isLevel(hadith.authenticity)
    ? LEVELS[hadith.authenticity]
    : { icon: CircleDashed, tone: "caution" as const };
  return (
    <Tag
      data-authenticity={hadith.authenticity}
      className={cn(
        "flex w-fit items-start gap-1.5 rounded-lg px-2.5 py-1 text-[0.94rem] font-semibold [&_svg]:mt-[calc((1lh-1.15em)/2)] [&_svg]:size-[1.15em] [&_svg]:shrink-0",
        tone === "plain" && "bg-highlight text-text [&_svg]:text-link",
        tone === "caution" && "bg-caution-soft text-caution",
        tone === "danger" && "bg-danger text-on-danger",
        className,
      )}
    >
      <Icon aria-hidden />
      <span>{label}</span>
    </Tag>
  );
}
