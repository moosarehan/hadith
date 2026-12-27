import type { QueryClient } from "@tanstack/react-query";
import { create } from "zustand";

import { api, ApiError, keys, loadChecks } from "@/lib/api/client";
import { isSignedOut } from "@/lib/api/errors";
import type { Answer, ConversationDetail, Hadith } from "@/lib/api/types";
import { reportSession } from "@/lib/auth/sessionEvents";
import { stageFor, START, type Stage, type StatusText } from "@/lib/chat/progress";
import { turnsFrom } from "@/lib/chat/turns";
import { keepQuestion } from "@/lib/pendingQuestion";
import { readEvents } from "@/lib/sse/parser";

export type StreamPhase = "running" | "stopped" | "failed" | "done";

/** A question that is being answered now, or the last one that was asked here. */
export interface Stream {
  question: string;
  phase: StreamPhase;
  /** The backend's own word for what it is doing. */
  status: string | null;
  /** What that word means for the page. */
  stage: Stage;
  /** The checked explanation while it arrives, one text for each statement. */
  draft: readonly string[];
  hadiths: readonly Hadith[];
  notices: readonly string[];
  answer: Answer | null;
  error: ApiError | null;
  /** When asking again is allowed, as a time from `Date.now()`. */
  retryAt: number;
}

interface StreamStore {
  streams: Readonly<Record<string, Stream>>;
}

export const useStreams = create<StreamStore>(() => ({ streams: {} }));

const controllers = new Map<string, AbortController>();

const start = (question: string): Stream => ({
  question, phase: "running", status: null, stage: START, draft: [], hadiths: [], notices: [], answer: null, error: null, retryAt: 0,
});

const put = (id: string, stream: Stream) => useStreams.setState(({ streams }) => ({ streams: { ...streams, [id]: stream } }));

/** Collects changes and shows them together, at most once per frame. */
function createPainter(id: string, first: Stream) {
  let latest = first;
  let frame: number | ReturnType<typeof setTimeout> | null = null;
  const useFrames = typeof requestAnimationFrame === "function";
  const paint = () => {
    frame = null;
    put(id, latest);
  };
  return {
    get current() {
      return latest;
    },
    change(update: Partial<Stream>) {
      latest = { ...latest, ...update };
      // A hidden tab gets no frames, so there the change is stored at once.
      if (useFrames && document.visibilityState === "visible") frame ??= requestAnimationFrame(paint);
      else paint();
    },
    finish(update: Partial<Stream>) {
      if (frame !== null && useFrames) cancelAnimationFrame(frame as number);
      latest = { ...latest, ...update };
      paint();
    },
  };
}

export const isAnswering = (id: string) => controllers.has(id);

export async function ask(client: QueryClient, id: string, question: string): Promise<void> {
  if (controllers.has(id)) return;
  const controller = new AbortController();
  controllers.set(id, controller);
  const painter = createPainter(id, start(question));
  painter.finish({});
  try {
    const answer = await follow(id, question, controller.signal, painter);
    remember(client, id, question, answer);
    painter.finish({ phase: "done", answer });
  } catch (error) {
    if (controllers.get(id) !== controller) return;
    if (controller.signal.aborted) {
      painter.finish({ phase: "stopped", draft: [] });
      void client.invalidateQueries({ queryKey: keys.conversation(id) });
      return;
    }
    if (isSignedOut(error)) {
      // The question waits in this tab and is asked once the person has signed in again.
      keepQuestion(question, id);
      reportSession("ended");
      return;
    }
    const failure = error instanceof ApiError ? error : new ApiError(0, "dropped");
    const saved = failure.code === "dropped" || failure.code === "network" ? await savedAnswer(client, id, question) : null;
    if (saved) painter.finish({ phase: "done", answer: saved });
    else painter.finish({ phase: "failed", draft: [], error: failure, retryAt: failure.retryAfter ? Date.now() + failure.retryAfter * 1000 : 0 });
  } finally {
    if (controllers.get(id) === controller) {
      controllers.delete(id);
      void client.invalidateQueries({ queryKey: keys.conversations });
    }
  }
}

async function follow(id: string, question: string, signal: AbortSignal, painter: ReturnType<typeof createPainter>): Promise<Answer> {
  const { parseAnswerEvent } = await loadChecks();
  const response = await api.ask(id, question, signal);
  if (!response.body) throw new ApiError(0, "dropped");
  try {
    for await (const raw of readEvents(response.body)) {
      const event = parseAnswerEvent(raw);
      if (!event) continue;
      if (event.type === "done") return event.answer;
      if (event.type === "error") throw new ApiError(200, event.code);
      if (event.type === "status") {
        const next = { status: event.status, stage: stageFor(event.status, painter.current.stage) };
        // A new search starts the explanation again.
        painter.change(event.status === "searching again" ? { ...next, draft: [] } : next);
      } else if (event.type === "token") {
        const draft = [...painter.current.draft];
        while (draft.length <= event.statement) draft.push("");
        draft[event.statement] += event.text;
        painter.change({ draft });
      } else if (event.type === "hadiths") painter.change({ hadiths: event.hadiths });
      else painter.change({ notices: event.notices });
    }
  } catch (error) {
    if (error instanceof ApiError || signal.aborted) throw error;
    throw new ApiError(0, "dropped");
  }
  throw new ApiError(0, "dropped");
}

/** Puts a finished answer into the cached conversation, so it is not downloaded a second time. */
function remember(client: QueryClient, id: string, question: string, answer: Answer) {
  client.setQueryData<ConversationDetail>(keys.conversation(id), (old) =>
    old && { ...old, messages: [...old.messages, { role: "user", text: question, answer: null }, { role: "assistant", text: null, answer }] },
  );
}

/** After a lost connection: was the question answered all the same? */
async function savedAnswer(client: QueryClient, id: string, question: string): Promise<Answer | null> {
  try {
    const conversation = await client.fetchQuery({ queryKey: keys.conversation(id), queryFn: () => api.conversation(id), staleTime: 0 });
    const last = turnsFrom(conversation.messages).at(-1);
    return last?.question === question ? last.answer : null;
  } catch {
    return null;
  }
}

/** Asks a question again, but only when it really has no answer yet. */
export async function askAgain(client: QueryClient, id: string, question: string): Promise<void> {
  if (controllers.has(id)) return;
  const saved = await savedAnswer(client, id, question);
  if (saved) put(id, { ...start(question), phase: "done", answer: saved });
  else await ask(client, id, question);
}

export const stop = (id: string) => controllers.get(id)?.abort();

export function forgetStream(id: string) {
  const controller = controllers.get(id);
  controllers.delete(id);
  controller?.abort();
  useStreams.setState(({ streams }) => ({ streams: Object.fromEntries(Object.entries(streams).filter(([key]) => key !== id)) }));
}

export function forgetAllStreams() {
  for (const controller of controllers.values()) controller.abort();
  controllers.clear();
  useStreams.setState({ streams: {} });
}

/** What a stream has reached. Only real events change it, never a timer. */
export function progressOf(stream: Stream | undefined): { text: StatusText | null; step: Stage["step"]; made: number } {
  if (!stream || stream.phase === "stopped" || stream.phase === "failed") return { text: null, step: stream?.stage.step ?? 0, made: stream?.stage.made ?? 0 };
  if (stream.phase === "running") return stream.stage;
  // The paper is only finished for an answer that stands on hadiths.
  const complete = stream.answer?.status === "answered" || stream.answer?.status === "evidence_only";
  return { text: stream.answer?.status === "not_found" ? "notFound" : "done", step: complete ? 3 : stream.stage.step, made: complete ? 1 : MADE_WITHOUT_ANSWER };
}

/** Where the paper stays when nothing was found, or when the backend asks back. */
export const MADE_WITHOUT_ANSWER = 0.34;
