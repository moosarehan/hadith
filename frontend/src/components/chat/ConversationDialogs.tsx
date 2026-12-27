"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useDelete, useRename } from "@/components/chat/useConversationActions";
import { Panel } from "@/components/layout/Panel";
import { errorText } from "@/lib/api/errors";
import type { Conversation } from "@/lib/api/types";

interface DialogProps {
  conversation: Conversation;
  onClose: () => void;
}

export function RenameDialog({ conversation, onClose }: DialogProps) {
  const t = useTranslations();
  const rename = useRename();
  const [title, setTitle] = useState(conversation.title);
  const [empty, setEmpty] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = title.replace(/\p{Cc}+/gu, " ").trim();
    if (next === "") return setEmpty(true);
    rename.mutate({ id: conversation.id, title: next }, { onSuccess: onClose });
  }

  const problem = empty ? t("chat.renameEmpty") : rename.error ? t(`errors.${errorText(rename.error)}`, { seconds: 0 }) : null;
  return (
    <Panel className="ruled small-window" labelledBy="rename-title" onClose={onClose}>
      <h2 id="rename-title">{t("chat.renameTitle")}</h2>
      <form onSubmit={submit} noValidate>
        <label htmlFor="conversation-name">{t("chat.renameLabel")}</label>
        <div className={problem ? "write bad" : "write"}>
          <input
            id="conversation-name"
            dir="auto"
            maxLength={200}
            autoFocus
            value={title}
            aria-invalid={empty || undefined}
            aria-describedby={problem ? "rename-problem" : undefined}
            onFocus={(event) => event.currentTarget.select()}
            onChange={(event) => {
              setTitle(event.target.value);
              setEmpty(false);
            }}
          />
        </div>
        <p id="rename-problem" role="alert" className="err" hidden={problem === null}>
          {problem}
        </p>
        <div className="choices">
          <button type="submit" className="go" disabled={rename.isPending}>
            {t("common.save")}
          </button>
          <button type="button" className="go second" onClick={onClose}>
            {t("common.cancel")}
          </button>
        </div>
      </form>
    </Panel>
  );
}

export function DeleteDialog({ conversation, onClose, onDeleted }: DialogProps & { onDeleted: () => void }) {
  const t = useTranslations();
  const remove = useDelete();
  return (
    <Panel role="alertdialog" className="ruled small-window" labelledBy="delete-title" onClose={onClose}>
      <h2 id="delete-title">{t("chat.deleteTitle")}</h2>
      {/* The two marks keep a title in another script from turning the sentence around. */}
      <p>{t("chat.deleteBody", { title: `\u2068${conversation.title}\u2069` })}</p>
      <p role="alert" className="err" hidden={!remove.error}>
        {remove.error ? t(`errors.${errorText(remove.error)}`, { seconds: 0 }) : null}
      </p>
      <div className="choices">
        <button type="button" className="go second" autoFocus onClick={onClose}>
          {t("common.cancel")}
        </button>
        <button
          type="button"
          className="go danger"
          disabled={remove.isPending}
          onClick={() =>
            remove.mutate(conversation.id, {
              onSuccess: () => {
                onClose();
                onDeleted();
              },
            })
          }
        >
          {t("chat.delete")}
        </button>
      </div>
    </Panel>
  );
}
