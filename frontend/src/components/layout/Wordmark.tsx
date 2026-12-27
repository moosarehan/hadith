import Link from "next/link";
import { useTranslations } from "next-intl";

import { Star } from "@/scene/fallback/Star";
import { cn } from "@/lib/utils";

export function Wordmark({ className, href = "/" }: { className?: string; href?: string }) {
  const t = useTranslations();
  return (
    <Link
      href={href}
      aria-label={t("nav.home")}
      className={cn("inline-flex min-h-11 items-center gap-2 text-lg font-bold tracking-tight whitespace-nowrap", className)}
    >
      <Star className="size-7 shrink-0 [--star-centre:var(--tile-jade)] [--star-recess:transparent]" />
      <span aria-hidden>{t("common.appName")}</span>
    </Link>
  );
}
