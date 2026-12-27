"use client";

import { Menu, Plus } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { Sidebar, SidebarContents } from "@/components/chat/Sidebar";
import { Wordmark } from "@/components/layout/Wordmark";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { progressOf, useStreams } from "@/lib/chat/streams";
import { useScene } from "@/scene/sceneStore";

export function ChatShell({ children }: { children: ReactNode }) {
  const t = useTranslations();
  const params = useParams<{ id?: string }>();
  const activeId = params.id ?? null;
  const [collapsed, setCollapsed] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const { star } = progressOf(useStreams((store) => (activeId ? store.streams[activeId] : undefined)));

  useEffect(() => useScene.getState().setStar(star), [star]);
  useEffect(() => () => useScene.getState().setStar("rest"), []);

  return (
    <div className="flex h-dvh overflow-hidden">
      <Sidebar activeId={activeId} collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-1 border-b border-rule bg-surface px-2 py-1 lg:hidden">
          <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
            <SheetTrigger asChild>
              <Button variant="quiet" size="icon" aria-label={t("chat.openSidebar")}>
                <Menu aria-hidden />
              </Button>
            </SheetTrigger>
            <SheetContent closeLabel={t("common.close")} aria-describedby={undefined}>
              <SheetTitle className="sr-only">{t("chat.conversations")}</SheetTitle>
              <SidebarContents activeId={activeId} onNavigate={() => setSheetOpen(false)} />
            </SheetContent>
          </Sheet>
          <Wordmark className="me-auto" />
          <Button asChild variant="quiet" size="icon">
            <Link href="/chat" aria-label={t("chat.newConversation")}>
              <Plus aria-hidden />
            </Link>
          </Button>
        </header>
        {children}
      </div>
    </div>
  );
}
