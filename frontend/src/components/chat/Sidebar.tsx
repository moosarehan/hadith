"use client";

import { BookOpenText, Info, PanelLeftClose, PanelLeftOpen, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { ConversationList } from "@/components/chat/ConversationList";
import { SettingsMenu } from "@/components/layout/SettingsMenu";
import { Wordmark } from "@/components/layout/Wordmark";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { Star } from "@/scene/fallback/Star";

const itemClass = "flex min-h-11 items-center gap-2.5 rounded-control px-2.5 text-[0.94rem] font-medium text-muted transition-colors hover:bg-sunk hover:text-text [&_svg]:size-[1.15rem] [&_svg]:shrink-0";

export function SidebarContents({
  activeId,
  toggle,
  onNavigate,
}: {
  activeId: string | null;
  toggle?: ReactNode;
  onNavigate?: () => void;
}) {
  const t = useTranslations();
  return (
    <div data-sidebar className="flex min-h-0 flex-1 flex-col gap-3 py-2">
      <div className="flex items-center justify-between gap-2 ps-4 pe-2">
        <Wordmark />
        {toggle}
      </div>
      <Button asChild variant="outline" className="mx-3 justify-start">
        <Link href="/chat" data-new-question onClick={onNavigate}>
          <Plus aria-hidden />
          {t("chat.newConversation")}
        </Link>
      </Button>
      <ConversationList activeId={activeId} onNavigate={onNavigate} />
      <div className="mx-3 flex items-end gap-1 border-t border-rule pt-2">
        <nav aria-label={t("nav.main")} className="min-w-0 flex-1">
          <Link href="/collections" onClick={onNavigate} className={itemClass}>
            <BookOpenText aria-hidden />
            {t("nav.collections")}
          </Link>
          <Link href="/about" onClick={onNavigate} className={itemClass}>
            <Info aria-hidden />
            {t("nav.about")}
          </Link>
        </nav>
        <SettingsMenu variant="quiet" signedIn />
      </div>
    </div>
  );
}

/** The panel beside the page. Put away, it leaves a narrow strip with the star. */
export function Sidebar({ activeId, collapsed, onToggle }: { activeId: string | null; collapsed: boolean; onToggle: () => void }) {
  const t = useTranslations();
  const toggle = (
    <Button variant="quiet" size="icon" aria-expanded={!collapsed} aria-label={collapsed ? t("chat.expandSidebar") : t("chat.collapseSidebar")} onClick={onToggle}>
      {collapsed ? <PanelLeftOpen aria-hidden className="rtl:-scale-x-100" /> : <PanelLeftClose aria-hidden className="rtl:-scale-x-100" />}
    </Button>
  );
  return (
    <aside className={cn("hidden min-h-0 shrink-0 flex-col border-e border-rule bg-surface lg:flex", collapsed ? "w-16" : "w-[19rem]")}>
      {collapsed ? (
        <div data-sidebar className="flex flex-col items-center gap-2 py-3">
          <Link href="/" aria-label={t("nav.home")} className="grid size-11 place-items-center rounded-control">
            <Star className="size-8 [--star-recess:transparent]" />
          </Link>
          {toggle}
          <Button asChild variant="outline" size="icon">
            <Link href="/chat" data-new-question aria-label={t("chat.newConversation")}>
              <Plus aria-hidden />
            </Link>
          </Button>
        </div>
      ) : (
        <SidebarContents activeId={activeId} toggle={toggle} />
      )}
    </aside>
  );
}
