/**
 * The only place where the backend's progress words are turned into what people see.
 * A word that is not listed here shows "Working on your answer" and leaves the paper as it is.
 */
export type StatusText = "reading" | "searching" | "checking" | "writing" | "verifying" | "unknown" | "done" | "notFound";

export interface Stage {
  text: StatusText;
  /** Which of the three stages is being worked on. 0: none yet. */
  step: 0 | 1 | 2 | 3;
  /** How far the marbled paper is combed, from 0 to 1. It waits there until the next event. */
  made: number;
}

export const START: Stage = { text: "unknown", step: 0, made: 0 };

const STAGES: Record<string, Stage> = {
  understanding: { text: "reading", step: 0, made: 0 },
  searching: { text: "searching", step: 1, made: 0.34 },
  "searching again": { text: "searching", step: 1, made: 0.34 },
  "checking hadiths": { text: "checking", step: 2, made: 0.72 },
  writing: { text: "writing", step: 2, made: 0.72 },
  verifying: { text: "verifying", step: 3, made: 1 },
};

export const stageFor = (backendStatus: string, before: Stage = START): Stage =>
  (Object.hasOwn(STAGES, backendStatus) && STAGES[backendStatus]) || { ...before, text: "unknown" };
