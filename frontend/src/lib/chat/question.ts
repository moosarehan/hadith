/** The backend's limits. Its count is by character, not by JavaScript's half characters. */
export const MAX_QUESTION = 4000;
export const SHOW_LIMIT_BELOW = 400;
const MAX_TITLE = 80;

export const countCharacters = (text: string) => [...text].length;

/** Removes invisible control characters, which the backend refuses. Line breaks and tabs stay. */
export const cleanQuestion = (text: string) => text.replace(/\p{Cc}/gu, (char) => ("\n\r\t".includes(char) ? char : "")).trim();

/** The backend never names a conversation, so its name is the start of the first question. */
export function titleFrom(question: string): string | undefined {
  const line = question.replace(/\p{Cc}+/gu, " ").replace(/\s+/g, " ").trim();
  const letters = [...line];
  if (letters.length <= MAX_TITLE) return line || undefined;
  const cut = letters.slice(0, MAX_TITLE - 1).join("");
  const space = cut.lastIndexOf(" ");
  return `${space > MAX_TITLE / 2 ? cut.slice(0, space) : cut}…`;
}
