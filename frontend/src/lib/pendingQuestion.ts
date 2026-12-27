/**
 * A question that still has to be asked after signing in. It waits in this tab only, and is taken
 * out exactly once. When it belongs to a conversation, only that conversation may take it.
 */
const KEY = "hl_pending_question";

interface Pending {
  question: string;
  conversation: string | null;
}

function read(): Pending | null {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(KEY) ?? "null");
    if (typeof value !== "object" || value === null) return null;
    const { question, conversation } = value as Partial<Pending>;
    return typeof question === "string" && question !== "" ? { question, conversation: conversation ?? null } : null;
  } catch {
    return null;
  }
}

export function keepQuestion(question: string, conversation: string | null = null) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ question, conversation }));
  } catch {
    // Storage can be switched off. Then the question has to be typed again.
  }
}

export const keptQuestion = () => read()?.question ?? null;

export const hasKeptQuestion = () => read() !== null;

export function dropQuestion() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // Nothing was stored.
  }
}

export function takeQuestion(conversation: string | null = null): string | null {
  const pending = read();
  if (!pending || pending.conversation !== conversation) return null;
  dropQuestion();
  return pending.question;
}
