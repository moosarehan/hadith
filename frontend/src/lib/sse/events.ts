import * as z from "zod";

import { answerSchema, hadithSchema } from "@/lib/api/schemas";
import type { Answer, Hadith } from "@/lib/api/types";
import type { ServerEvent } from "@/lib/sse/parser";

/** What the backend sends while it answers. openapi.json does not describe these. */
export type AnswerEvent =
  | { type: "status"; status: string }
  | { type: "token"; statement: number; text: string }
  | { type: "hadiths"; hadiths: Hadith[] }
  | { type: "notices"; notices: string[] }
  | { type: "done"; answer: Answer }
  | { type: "error"; code: string };

const statusSchema = z.object({ status: z.string() });
const tokenSchema = z.object({ statement: z.number().int().nonnegative(), text: z.string() });
const failureSchema = z.object({ code: z.string() });

/** Returns null for an event this version does not know, so new events never break the page. */
export function parseAnswerEvent({ event, data }: ServerEvent): AnswerEvent | null {
  switch (event) {
    case "status":
      return { type: "status", ...statusSchema.parse(JSON.parse(data)) };
    case "token":
      return { type: "token", ...tokenSchema.parse(JSON.parse(data)) };
    case "hadiths":
      return { type: "hadiths", hadiths: z.array(hadithSchema).parse(JSON.parse(data)) };
    case "notices":
      return { type: "notices", notices: z.array(z.string()).parse(JSON.parse(data)) };
    case "done":
      return { type: "done", answer: answerSchema.parse(JSON.parse(data)) };
    case "error":
      return { type: "error", ...failureSchema.parse(JSON.parse(data)) };
    default:
      return null;
  }
}
