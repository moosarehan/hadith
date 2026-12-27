"use client";

import { ArrowLeft } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import { Authenticity } from "@/components/hadith/Authenticity";
import { HadithCard } from "@/components/hadith/HadithCard";
import { TextLanguageSwitch } from "@/components/hadith/TextLanguageSwitch";
import { FamilyDrawer } from "@/components/imported/family-drawer";
import { useReducedMotion } from "@/components/layout/Preferences";
import { Button } from "@/components/ui/button";
import type { Hadith } from "@/lib/api/types";
import { showOrigin } from "@/lib/showOrigin";
import { cn } from "@/lib/utils";

/** The hadith somebody chose. `turn` counts the choices, so choosing the same one again works too. */
export interface Chosen {
  hadithId: string;
  origin: DOMRect;
  turn: number;
}

interface SourcesProps {
  hadiths: readonly Hadith[];
  chosen: Chosen | null;
}

/** The page of sources beside the answer, on wide screens. */
export function SourcesPanel({ hadiths, chosen, onLeave }: SourcesProps & { onLeave: () => void }) {
  const t = useTranslations("hadith");
  const scroller = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    const card = chosen && [...(scroller.current?.querySelectorAll<HTMLElement>("[data-hadith]") ?? [])].find((item) => item.dataset.hadith === chosen.hadithId);
    if (!card) return;
    card.scrollIntoView({ block: "start" });
    card.querySelector<HTMLElement>("article")?.focus({ preventScroll: true });
    if (!reducedMotion) showOrigin(chosen.origin, card.getBoundingClientRect());
  }, [chosen, reducedMotion]);

  return (
    <aside
      aria-label={t("sources")}
      className="hidden w-[27rem] shrink-0 flex-col border-s border-rule bg-page xl:flex"
      onKeyDown={(event) => {
        if (event.key === "Escape") onLeave();
      }}
    >
      <div className="grid gap-3 border-b border-rule bg-surface px-4 py-3">
        <h2 className="headline text-xl">{t("sources")}</h2>
        <TextLanguageSwitch />
      </div>
      <div ref={scroller} tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        {hadiths.length === 0 ? <p className="px-5 py-4 text-muted">{t("sourcesEmpty")}</p> : null}
        <ul className="grid gap-3 p-3 empty:hidden">
          {hadiths.map((hadith) => {
            const highlighted = hadith.hadith_id === chosen?.hadithId;
            return (
              <li
                key={hadith.hadith_id}
                data-hadith={hadith.hadith_id}
                className={cn("panel scroll-mt-3 p-4 transition-colors", highlighted && "border-primary ring-1 ring-primary")}
              >
                <HadithCard hadith={hadith} foldable highlighted={highlighted} />
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}

/** The same sources on smaller screens: a list, and one hadith at a time. */
export function SourcesDrawer({
  hadiths,
  chosen,
  open,
  onOpenChange,
  onLeave,
  onShowList,
  onChoose,
}: SourcesProps & {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onLeave: () => void;
  onShowList: () => void;
  onChoose: (hadithId: string, origin: DOMRect) => void;
}) {
  const t = useTranslations();
  const hadith = hadiths.find((item) => item.hadith_id === chosen?.hadithId);
  return (
    <FamilyDrawer
      open={open}
      onOpenChange={onOpenChange}
      returnFocus={onLeave}
      title={t("hadith.sources")}
      closeLabel={t("common.close")}
      view={hadith?.hadith_id ?? "list"}
      toolbar={hadith ? <TextLanguageSwitch /> : null}
    >
      {hadith ? (
        <div className="grid gap-3">
          <HadithCard hadith={hadith} foldable />
          {hadiths.length > 1 ? (
            <Button variant="outline" className="justify-self-start" onClick={onShowList}>
              <ArrowLeft aria-hidden className="rtl:-scale-x-100" />
              {t("hadith.sources")}
            </Button>
          ) : null}
        </div>
      ) : (
        <ul>
          {hadiths.map((item) => (
            <li key={item.hadith_id} className="border-b border-rule last:border-b-0">
              <button
                type="button"
                className="grid min-h-11 w-full gap-1 py-3 text-start"
                onClick={(event) => onChoose(item.hadith_id, event.currentTarget.getBoundingClientRect())}
              >
                <span lang="en" dir="ltr" className="text-lg font-semibold text-link rtl:text-right">
                  {item.citation}
                </span>
                <Authenticity as="span" hadith={item} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </FamilyDrawer>
  );
}
