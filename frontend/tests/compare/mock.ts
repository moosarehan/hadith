import type { Page } from "@playwright/test";

import type { Answer, Hadith } from "@/lib/api/types";

import { collections } from "./sample.ts";

export interface MockData {
  conversations: { id: string; title: string; messages: { role: "user" | "assistant"; text: string | null; answer: Answer | null }[] }[];
  hadiths: Record<string, Hadith[]>;
}

/**
 * Answers every request of the site inside the page, so no backend is needed. The event stream
 * waits: `window.answers.send(event, data)` sends the next event exactly when a test wants it.
 */
export async function mockApi(page: Page, data: MockData = { conversations: [], hadiths: {} }) {
  await page.addInitScript(
    ({ data, collections }) => {
      const time = "2026-01-01T00:00:00Z";
      const real = window.fetch.bind(window);
      const encoder = new TextEncoder();
      let stream: ReadableStreamDefaultController<Uint8Array> | null = null;
      Object.assign(window, {
        answers: {
          send(event: string, payload: unknown) {
            stream?.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`));
            if (event === "done" || event === "error") stream?.close();
          },
          get open() {
            return stream !== null;
          },
        },
      });
      const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
      const missing = () => json({ error: { code: "not_found", message: "missing" } }, 404);
      const head = ({ id, title }: { id: string; title: string }) => ({ id, title, created_at: time, updated_at: time });
      window.fetch = async (input, init) => {
        const url = new URL(input instanceof Request ? input.url : input, location.href);
        if (!url.pathname.startsWith("/api/")) return real(input, init);
        const path = url.pathname.slice(4);
        const id = path.split("/")[2];
        const found = data.conversations.find((item) => item.id === id);
        if (path === "/collections") return json(collections);
        if (path === "/conversations" && init?.method === "POST") {
          const made = { id: "00000000-0000-4000-8000-000000000001", title: (JSON.parse(String(init.body)) as { title?: string }).title ?? "", messages: [] };
          data.conversations.unshift(made);
          return json(head(made), 201);
        }
        if (path === "/conversations") return json({ items: data.conversations.map(head), total: data.conversations.length, limit: 30, offset: 0 });
        if (path.endsWith("/messages/stream")) return new Response(new ReadableStream({ start: (controller) => void (stream = controller) }), { headers: { "Content-Type": "text/event-stream" } });
        if (path.startsWith("/conversations/")) return found ? json({ ...head(found), messages: found.messages }) : missing();
        if (path.startsWith("/hadiths/")) {
          const list = data.hadiths[path.slice("/hadiths/".length)];
          return list ? json(list) : missing();
        }
        return json({}, 404);
      };
    },
    { data, collections },
  );
}
