/**
 * The only place where the backend's progress words are turned into what people see.
 * A word that is not listed here shows "Working on your answer".
 */
export type StarState = "rest" | "searching" | "checking" | "verifying" | "done" | "notFound" | "error";

export type StatusText = "reading" | "searching" | "checking" | "writing" | "verifying" | "answering" | "unknown" | "done" | "notFound";

export interface Stage {
  star: StarState;
  text: StatusText;
}

const STAGES: Record<string, Stage> = {
  understanding: { star: "rest", text: "reading" },
  searching: { star: "searching", text: "searching" },
  "searching again": { star: "searching", text: "searching" },
  "checking hadiths": { star: "checking", text: "checking" },
  writing: { star: "checking", text: "writing" },
  verifying: { star: "verifying", text: "verifying" },
};

const UNKNOWN: Stage = { star: "rest", text: "unknown" };

export function stageFor(backendStatus: string | null): Stage {
  return (backendStatus !== null && Object.hasOwn(STAGES, backendStatus) && STAGES[backendStatus]) || UNKNOWN;
}
