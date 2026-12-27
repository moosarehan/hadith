import * as z from "zod";

import type { Answer, Collection, Conversation, ConversationDetail, Hadith, User } from "@/lib/api/types";

/**
 * Checks for data that arrives while the site runs. The types come from openapi.json. Nothing here
 * changes a value, so hadith text passes through exactly as it was sent.
 */
export const hadithSchema = z.object({
  hadith_id: z.string(),
  citation: z.string(),
  chapter: z.string().nullable(),
  text_ar: z.string().nullable(),
  text_en: z.string().nullable(),
  text_ur: z.string().nullable(),
  authenticity: z.string(),
  authenticity_label: z.string(),
  grades: z.array(z.object({ scholar: z.string(), grade: z.string(), grade_class: z.string() })),
  notices: z.array(z.string()),
}) satisfies z.ZodType<Hadith>;

export const answerSchema = z.object({
  message_id: z.string(),
  route: z.string(),
  status: z.enum(["answered", "evidence_only", "not_found", "needs_clarification", "general"]),
  answer: z.array(z.object({ text: z.string(), citations: z.array(z.string()) })),
  hadiths: z.array(hadithSchema),
  more_hadiths: z.array(hadithSchema),
  notices: z.array(z.string()),
}) satisfies z.ZodType<Answer>;

export const collectionsSchema = z.array(z.object({ id: z.string(), name: z.string(), count: z.number() })) satisfies z.ZodType<Collection[]>;

export const userSchema = z.object({ id: z.string(), email: z.string(), created_at: z.string() }) satisfies z.ZodType<User>;

export const sessionSchema = z.object({ user: userSchema });

export const conversationSchema = z.object({
  id: z.string(),
  title: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
}) satisfies z.ZodType<Conversation>;

export const conversationPageSchema = z.object({
  items: z.array(conversationSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export const conversationDetailSchema = conversationSchema.extend({
  messages: z.array(
    z.object({
      role: z.enum(["user", "assistant"]),
      text: z.string().nullish(),
      answer: answerSchema.nullish(),
    }),
  ),
}) satisfies z.ZodType<ConversationDetail>;

export const hadithsSchema = z.array(hadithSchema);

/** The backend's real error body. openapi.json describes 422 differently, so it is written here. */
export const errorBodySchema = z.object({ error: z.object({ code: z.string(), message: z.string() }) });
