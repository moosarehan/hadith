import type { Answer, HistoryItem } from "@/lib/api/types";

/** One question and what came back for it. */
export interface Turn {
  question: string;
  answer: Answer | null;
}

/**
 * Pairs questions with answers. When a connection was lost, the backend keeps the question without
 * an answer, and asking again stores it a second time. Such repeats are shown once.
 */
export function turnsFrom(messages: readonly HistoryItem[]): Turn[] {
  const turns: Turn[] = [];
  for (const message of messages) {
    const last = turns.at(-1);
    if (message.role === "user") {
      const question = message.text ?? "";
      if (last && last.answer === null && last.question === question) continue;
      turns.push({ question, answer: null });
    } else if (message.answer) {
      if (last && last.answer === null) last.answer = message.answer;
      else turns.push({ question: "", answer: message.answer });
    }
  }
  return turns;
}
