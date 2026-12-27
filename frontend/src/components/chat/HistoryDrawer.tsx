"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { SignOut } from "@/components/auth/SignOut";
import { DeleteDialog, RenameDialog } from "@/components/chat/ConversationDialogs";
import { useConversations } from "@/components/chat/useConversationActions";
import { Panel } from "@/components/layout/Panel";
import { Marble } from "@/components/paper/Marble";
import { keys } from "@/lib/api/client";
import type { Conversation, ConversationDetail } from "@/lib/api/types";
import { detectLanguage } from "@/lib/i18n/script";
import { paperFor } from "@/scene/papers";

/** Everything that was asked before. Each question keeps the paper it was given. */
export function HistoryDrawer({ onClose }: { onClose: () => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const client = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const { items, isPending, isError, refetch, hasNextPage, isFetchingNextPage, fetchNextPage } = useConversations();
  const [dialog, setDialog] = useState<{ kind: "rename" | "delete"; conversation: Conversation } | null>(null);
  /** The question itself decides about the paper. It is known once the conversation was opened. */
  const questionOf = ({ id, title }: Conversation) => client.getQueryData<ConversationDetail>(keys.conversation(id))?.messages[0]?.text ?? title;

  return (
    <Panel className="drawer ruled" label={t("book.yourQuestions")} onClose={onClose}>
      <h2>{t("book.yourQuestions")}</h2>
      <Link href="/chat" className="go" onClick={onClose} data-new-question>
        {t("book.newQuestion")}
      </Link>
      {isPending ? <p>{t("common.loading")}</p> : null}
      {isError && items.length === 0 ? (
        <div>
          <p role="alert">{t("chat.conversationsFailed")}</p>
          <button type="button" className="link" onClick={() => void refetch()}>
            {t("common.tryAgain")}
          </button>
        </div>
      ) : null}
      {!isPending && !isError && items.length === 0 ? <p>{t("chat.noConversations")}</p> : null}
      {items.length > 0 ? (
        <ul>
          {items.map((conversation) => {
            const active = pathname === `/chat/${conversation.id}`;
            const language = detectLanguage(conversation.title);
            return (
              <li key={conversation.id} lang={language} dir={language === "en" || language === "hi" ? "ltr" : "rtl"} aria-current={active ? "page" : undefined}>
                <Marble recipe={paperFor(questionOf(conversation))} w={112} h={112} zoom={0.16} />
                <b>
                  <Link href={`/chat/${conversation.id}`} prefetch={false} onClick={onClose}>
                    {conversation.title}
                  </Link>
                </b>
                {active ? (
                  <span lang={locale}>
                    <button type="button" className="link" onClick={() => setDialog({ kind: "rename", conversation })}>
                      {t("chat.rename")}
                    </button>
                    <button type="button" className="link" onClick={() => setDialog({ kind: "delete", conversation })}>
                      {t("chat.delete")}
                    </button>
                  </span>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      {hasNextPage ? (
        <button type="button" className="link" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
          {t(isFetchingNextPage ? "chat.loadingMore" : "chat.loadMore")}
        </button>
      ) : null}
      <SignOut className="link" />
      {dialog?.kind === "rename" ? <RenameDialog conversation={dialog.conversation} onClose={() => setDialog(null)} /> : null}
      {dialog?.kind === "delete" ? (
        <DeleteDialog
          conversation={dialog.conversation}
          onClose={() => setDialog(null)}
          onDeleted={() => {
            onClose();
            router.push("/chat");
          }}
        />
      ) : null}
    </Panel>
  );
}
