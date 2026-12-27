"use client";

import { Ellipsis, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { DeleteDialog, RenameDialog } from "@/components/chat/ConversationDialogs";
import { useConversations } from "@/components/chat/useConversationActions";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import type { Conversation } from "@/lib/api/types";
import { detectLanguage } from "@/lib/i18n/script";
import { cn } from "@/lib/utils";

export function ConversationList({ activeId, onNavigate }: { activeId: string | null; onNavigate?: () => void }) {
  const t = useTranslations();
  const router = useRouter();
  const { items, isPending, isError, refetch, hasNextPage, isFetchingNextPage, fetchNextPage } = useConversations();
  const [dialog, setDialog] = useState<{ kind: "rename" | "delete"; conversation: Conversation } | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = end.current;
    if (!element || !hasNextPage) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) void fetchNextPage();
    }, { root: list.current, rootMargin: "160px" });
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasNextPage, fetchNextPage, items.length]);

  function returnFocus() {
    const id = dialog?.conversation.id;
    const options = id ? list.current?.querySelector<HTMLElement>(`[data-options-for="${id}"]`) : null;
    // After a deletion its button is gone, so the focus goes to the start of the list's panel.
    (options ?? list.current?.closest("[data-sidebar]")?.querySelector<HTMLElement>("[data-new-question]"))?.focus();
  }

  return (
    <nav aria-label={t("chat.conversations")} ref={list} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 [scrollbar-width:thin]">
      {isPending ? <p className="px-3 py-2 text-muted">{t("common.loading")}</p> : null}
      {isError && items.length === 0 ? (
        <div className="grid justify-items-start gap-1 px-3 py-2">
          <p role="alert">{t("chat.conversationsFailed")}</p>
          <Button variant="outline" onClick={() => void refetch()}>
            {t("common.tryAgain")}
          </Button>
        </div>
      ) : null}
      {!isPending && !isError && items.length === 0 ? <p className="px-3 py-2 text-muted">{t("chat.noConversations")}</p> : null}
      <ul>
        {items.map((conversation) => {
          const active = conversation.id === activeId;
          return (
            <li key={conversation.id} className={cn("group flex items-center rounded-control transition-colors", active ? "bg-highlight" : "hover:bg-sunk")}>
              <Link
                href={`/chat/${conversation.id}`}
                aria-current={active ? "page" : undefined}
                title={conversation.title}
                onClick={onNavigate}
                className={cn("flex min-h-11 min-w-0 flex-1 items-center rounded-control px-3", active && "font-semibold")}
              >
                <span dir="auto" lang={detectLanguage(conversation.title)} className="truncate leading-[2.1] lang-en:leading-normal">
                  {conversation.title}
                </span>
              </Link>
              <DropdownMenu modal={false}>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="quiet"
                    size="icon"
                    // A pointer that can hover only needs the button on the row it is on.
                    className={cn(!active && "[@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-focus-within:opacity-100 [@media(hover:hover)]:group-hover:opacity-100 data-[state=open]:opacity-100!")}
                    data-options-for={conversation.id}
                    aria-label={t("chat.optionsFor", { title: conversation.title })}
                  >
                    <Ellipsis aria-hidden />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onSelect={() => setDialog({ kind: "rename", conversation })}>
                    <Pencil aria-hidden />
                    {t("chat.rename")}
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => setDialog({ kind: "delete", conversation })}>
                    <Trash2 aria-hidden />
                    {t("chat.delete")}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
          );
        })}
      </ul>
      {hasNextPage ? (
        <div ref={end} className="p-2">
          <Button variant="quiet" className="w-full" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
            {isFetchingNextPage ? t("chat.loadingMore") : t("chat.loadMore")}
          </Button>
        </div>
      ) : null}
      {dialog?.kind === "rename" ? (
        <RenameDialog conversation={dialog.conversation} onClose={() => setDialog(null)} returnFocus={returnFocus} />
      ) : null}
      {dialog?.kind === "delete" ? (
        <DeleteDialog
          conversation={dialog.conversation}
          onClose={() => setDialog(null)}
          returnFocus={returnFocus}
          onDeleted={() => {
            if (dialog.conversation.id === activeId) router.push("/chat");
          }}
        />
      ) : null}
    </nav>
  );
}
