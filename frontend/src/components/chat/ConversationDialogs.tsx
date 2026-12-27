"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useDelete, useRename } from "@/components/chat/useConversationActions";
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorText } from "@/lib/api/errors";
import type { Conversation } from "@/lib/api/types";

interface DialogProps {
  conversation: Conversation;
  onClose: () => void;
  /** Puts the focus back where the dialog was opened from. */
  returnFocus: () => void;
}

export function RenameDialog({ conversation, onClose, returnFocus }: DialogProps) {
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
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        closeLabel={t("common.close")}
        aria-describedby={undefined}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          returnFocus();
        }}
      >
        <DialogTitle>{t("chat.renameTitle")}</DialogTitle>
        <form onSubmit={submit} noValidate className="grid gap-2">
          <Label htmlFor="conversation-name">{t("chat.renameLabel")}</Label>
          <Input
            id="conversation-name"
            dir="auto"
            maxLength={200}
            value={title}
            aria-invalid={empty || undefined}
            aria-describedby={problem ? "rename-problem" : undefined}
            onFocus={(event) => event.currentTarget.select()}
            onChange={(event) => {
              setTitle(event.target.value);
              setEmpty(false);
            }}
          />
          <p id="rename-problem" role="alert" className="text-danger empty:hidden">
            {problem}
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={rename.isPending}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function DeleteDialog({ conversation, onClose, returnFocus, onDeleted }: DialogProps & { onDeleted: () => void }) {
  const t = useTranslations();
  const remove = useDelete();
  return (
    <AlertDialog open onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          returnFocus();
        }}
      >
        <AlertDialogTitle>{t("chat.deleteTitle")}</AlertDialogTitle>
        <AlertDialogDescription dir="auto">{t("chat.deleteBody", { title: conversation.title })}</AlertDialogDescription>
        <p role="alert" className="text-danger empty:hidden">
          {remove.error ? t(`errors.${errorText(remove.error)}`, { seconds: 0 }) : null}
        </p>
        <DialogFooter>
          <AlertDialogCancel asChild>
            <Button variant="outline">{t("common.cancel")}</Button>
          </AlertDialogCancel>
          <Button
            variant="danger"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutate(conversation.id, {
                onSuccess: () => {
                  onDeleted();
                  onClose();
                },
              })
            }
          >
            {t("chat.delete")}
          </Button>
        </DialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
