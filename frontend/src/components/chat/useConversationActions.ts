"use client";

import { useInfiniteQuery, useMutation, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { useMemo } from "react";

import { api, ApiError, keys } from "@/lib/api/client";
import type { Conversation, ConversationDetail } from "@/lib/api/types";
import { titleFrom } from "@/lib/chat/question";
import { ask, forgetStream } from "@/lib/chat/streams";

type Page = Awaited<ReturnType<typeof api.conversations>>;

export function useConversations() {
  const query = useInfiniteQuery({
    queryKey: keys.conversations,
    queryFn: ({ pageParam, signal }) => api.conversations(pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total && last.items.length > 0 ? last.offset + last.items.length : undefined),
  });
  const items = useMemo(() => {
    // The list moves while it is being read, so the same conversation can appear on two pages.
    const seen = new Map<string, Conversation>();
    for (const page of query.data?.pages ?? []) for (const item of page.items) if (!seen.has(item.id)) seen.set(item.id, item);
    return [...seen.values()];
  }, [query.data]);
  return { ...query, items };
}

/** Creates a conversation named after its first question, and asks that question in it. */
export function useStartConversation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (question: string) => api.createConversation(titleFrom(question)),
    onSuccess: (conversation, question) => {
      client.setQueryData<ConversationDetail>(keys.conversation(conversation.id), { ...conversation, messages: [] });
      void client.invalidateQueries({ queryKey: keys.conversations });
      void ask(client, conversation.id, question);
    },
  });
}

export function useRename() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => api.renameConversation(id, title),
    onSuccess: (renamed) => {
      client.setQueryData<InfiniteData<Page, number>>(keys.conversations, (old) =>
        old && { ...old, pages: old.pages.map((page) => ({ ...page, items: page.items.map((item) => (item.id === renamed.id ? renamed : item)) })) },
      );
      client.setQueryData<ConversationDetail>(keys.conversation(renamed.id), (old) => old && { ...old, title: renamed.title });
    },
  });
}

export function useDelete() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      try {
        await api.deleteConversation(id);
      } catch (error) {
        // It is already gone, perhaps deleted in another tab. That is what was asked for.
        if (!(error instanceof ApiError && error.status === 404)) throw error;
      }
    },
    onSuccess: (_, id) => {
      forgetStream(id);
      client.removeQueries({ queryKey: keys.conversation(id) });
      client.setQueryData<InfiniteData<Page, number>>(keys.conversations, (old) =>
        old && { ...old, pages: old.pages.map((page) => ({ ...page, items: page.items.filter((item) => item.id !== id) })) },
      );
      void client.invalidateQueries({ queryKey: keys.conversations });
    },
  });
}
