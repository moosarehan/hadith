import { http, HttpResponse, type HttpHandler } from "msw";

import type { Answer, Hadith } from "@/lib/api/types";

import { EXACT, HADITHS, hadith, LONG, NO_NUMBER } from "./hadiths.ts";

/**
 * A small stand-in for the FastAPI backend. It keeps users, sessions and conversations in memory
 * and follows the real rules: form sign-in, refresh tokens that work once, the same error bodies
 * and the same event stream. What a question contains decides how it is answered.
 */
interface Turn {
  role: "user" | "assistant";
  text: string | null;
  answer: Answer | null;
}

interface Conversation {
  id: string;
  owner: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: Turn[];
  busy: boolean;
}

export interface FakeBackend {
  handlers: HttpHandler[];
  log: { refreshes: number; refreshFailures: number; cancelled: number; forwardedFor: (string | null)[]; asked: string[] };
  expireAccessTokens: () => void;
}

const error = (status: number, code: string, message: string, headers?: Record<string, string>) =>
  HttpResponse.json({ error: { code, message } }, { status, headers });

const wait = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true });
  });

const URDU_LETTERS = /[\u0600-\u06FF]/;

export function answerFor(question: string): Answer {
  const base = { message_id: crypto.randomUUID(), route: "search", hadiths: [] as Hadith[], more_hadiths: [] as Hadith[], notices: [] as string[] };
  const one = HADITHS.sahihByCollection;
  if (/not found/i.test(question)) {
    const text = "[FIXTURE BACKEND REPLY: NOTHING FOUND]";
    return { ...base, status: "not_found", answer: [{ text, citations: [] }], notices: [text] };
  }
  if (/evidence/i.test(question)) {
    return { ...base, status: "evidence_only", answer: [], hadiths: [one, HADITHS.daif], notices: ["[FIXTURE NOTICE: ONLY HADITHS]"] };
  }
  if (/clarify/i.test(question)) {
    return { ...base, status: "needs_clarification", answer: [{ text: "[FIXTURE BACKEND QUESTION]", citations: [] }] };
  }
  if (/general/i.test(question)) {
    return { ...base, status: "general", answer: [{ text: "[FIXTURE GENERAL ANSWER]", citations: [] }] };
  }
  if (/script/i.test(question)) {
    return {
      ...base,
      status: "answered",
      answer: [{ text: "<script>alert(1)</script> <img src=x onerror=alert(1)>", citations: [one.hadith_id] }],
      hadiths: [hadith({ text_en: "<script>alert(1)</script>" })],
    };
  }
  if (/every grade/i.test(question)) {
    const all = [...Object.values(HADITHS), EXACT, LONG, NO_NUMBER];
    return {
      ...base,
      status: "answered",
      answer: all.map((item, index) => ({ text: `[FIXTURE STATEMENT ${index + 1}]`, citations: [item.hadith_id] })),
      hadiths: all,
      notices: ["[FIXTURE NOTICE: WEAK HADITHS ARE INCLUDED]"],
    };
  }
  const urdu = URDU_LETTERS.test(question);
  return {
    ...base,
    status: "answered",
    answer: urdu
      ? [
          { text: "[آزمائشی جواب کا پہلا جملہ]", citations: [one.hadith_id] },
          { text: "[آزمائشی جواب کا دوسرا جملہ]", citations: [HADITHS.sahih.hadith_id, HADITHS.daif.hadith_id] },
        ]
      : [
          { text: "[FIXTURE STATEMENT ONE] It is long enough to run over more than one line on a small screen, as real statements do.", citations: [one.hadith_id] },
          { text: "[FIXTURE STATEMENT TWO]", citations: [HADITHS.sahih.hadith_id, HADITHS.daif.hadith_id] },
        ],
    hadiths: [one, HADITHS.sahih, HADITHS.daif],
    more_hadiths: [EXACT],
    notices: ["[FIXTURE NOTICE: NOT A RULING]"],
  };
}

export function createBackend({
  base = "http://backend.test/api/v1",
  stepMs = 0,
  alwaysUser,
}: {
  base?: string;
  stepMs?: number;
  /** Everybody is this user. For tests of pages, where no token exists. */
  alwaysUser?: string;
} = {}): FakeBackend {
  const users = new Map<string, { id: string; email: string; password: string; created_at: string }>();
  const access = new Map<string, string>();
  const refresh = new Map<string, { user: string; family: string; used: boolean }>();
  const conversations = new Map<string, Conversation>();
  const log: FakeBackend["log"] = { refreshes: 0, refreshFailures: 0, cancelled: 0, forwardedFor: [], asked: [] };
  let clock = Date.now();
  const now = () => new Date((clock += 1000)).toISOString();

  const issue = (user: string, family: string = crypto.randomUUID()) => {
    const tokens = { access_token: `access-${crypto.randomUUID()}`, refresh_token: `refresh-${crypto.randomUUID()}`, token_type: "bearer", expires_in: 900 };
    access.set(tokens.access_token, user);
    refresh.set(tokens.refresh_token, { user, family, used: false });
    return HttpResponse.json(tokens);
  };
  const userOf = (request: Request) => alwaysUser ?? access.get(request.headers.get("authorization")?.replace("Bearer ", "") ?? "");
  const unauthorized = () => error(401, "unauthorized", "Not authenticated");
  const own = (request: Request, id: unknown) => {
    const found = conversations.get(String(id));
    return found && found.owner === userOf(request) ? found : undefined;
  };
  const view = ({ id, title, created_at, updated_at }: Conversation) => ({ id, title, created_at, updated_at });

  const signedIn =
    (resolve: (info: { request: Request; params: Record<string, unknown> }) => Response | Promise<Response>) =>
    (info: { request: Request; params: Record<string, unknown> }) =>
      userOf(info.request) ? resolve(info) : unauthorized();

  const handlers: HttpHandler[] = [
    http.post(`${base}/auth/register`, async ({ request }) => {
      log.forwardedFor.push(request.headers.get("x-forwarded-for"));
      const { email, password } = (await request.json()) as { email: string; password: string };
      if (users.has(email)) return error(409, "email_taken", "This email is already registered");
      const user = { id: crypto.randomUUID(), email, password, created_at: now() };
      users.set(email, user);
      return HttpResponse.json({ id: user.id, email, created_at: user.created_at }, { status: 201 });
    }),
    http.post(`${base}/auth/login`, async ({ request }) => {
      log.forwardedFor.push(request.headers.get("x-forwarded-for"));
      const form = new URLSearchParams(await request.text());
      if (form.get("username")?.startsWith("limited")) return error(429, "rate_limited", "Too many requests", { "Retry-After": "7" });
      const user = users.get(form.get("username") ?? "");
      if (!user || user.password !== form.get("password")) return error(401, "unauthorized", "Incorrect email or password");
      return issue(user.email);
    }),
    http.post(`${base}/auth/refresh`, async ({ request }) => {
      const { refresh_token: token } = (await request.json()) as { refresh_token: string };
      const stored = refresh.get(token);
      if (stepMs > 0) await wait(stepMs);
      if (!stored || stored.used) {
        log.refreshFailures++;
        // A token used twice ends the whole session, as in the real backend.
        if (stored) for (const [key, value] of refresh) if (value.family === stored.family) refresh.delete(key);
        return error(401, "unauthorized", "Invalid refresh token");
      }
      stored.used = true;
      log.refreshes++;
      return issue(stored.user, stored.family);
    }),
    http.post(`${base}/auth/logout`, async ({ request }) => {
      if (!userOf(request)) return unauthorized();
      const { refresh_token: token } = (await request.json()) as { refresh_token: string };
      refresh.delete(token);
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(`${base}/auth/me`, signedIn(({ request }) => {
      const user = users.get(userOf(request) ?? "");
      return user ? HttpResponse.json({ id: user.id, email: user.email, created_at: user.created_at }) : unauthorized();
    })),
    http.get(`${base}/conversations`, signedIn(({ request }) => {
      const query = new URL(request.url).searchParams;
      const [limit, offset] = [Number(query.get("limit") ?? 20), Number(query.get("offset") ?? 0)];
      const all = [...conversations.values()].filter((item) => item.owner === userOf(request)).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
      return HttpResponse.json({ items: all.slice(offset, offset + limit).map(view), total: all.length, limit, offset });
    })),
    http.post(`${base}/conversations`, signedIn(async ({ request }) => {
      const { title = "New conversation" } = (await request.json()) as { title?: string };
      if (title.length > 200 || /[\u0000-\u001f]/.test(title)) return error(422, "validation_error", "Invalid title");
      const time = now();
      const item: Conversation = { id: crypto.randomUUID(), owner: userOf(request) ?? "", title, created_at: time, updated_at: time, messages: [], busy: false };
      conversations.set(item.id, item);
      return HttpResponse.json(view(item), { status: 201 });
    })),
    http.get(`${base}/conversations/:id`, signedIn(({ request, params }) => {
      const item = own(request, params.id);
      return item ? HttpResponse.json({ ...view(item), messages: item.messages }) : error(404, "not_found", "Conversation not found");
    })),
    http.patch(`${base}/conversations/:id`, signedIn(async ({ request, params }) => {
      const item = own(request, params.id);
      if (!item) return error(404, "not_found", "Conversation not found");
      item.title = ((await request.json()) as { title: string }).title;
      return HttpResponse.json(view(item));
    })),
    http.delete(`${base}/conversations/:id`, signedIn(({ request, params }) => {
      const item = own(request, params.id);
      if (!item) return error(404, "not_found", "Conversation not found");
      if (item.busy) return error(409, "conversation_busy", "Busy");
      conversations.delete(item.id);
      return new HttpResponse(null, { status: 204 });
    })),
    http.post(`${base}/conversations/:id/messages/stream`, signedIn(async ({ request, params }) => {
      const item = own(request, params.id);
      if (!item) return error(404, "not_found", "Conversation not found");
      const { message } = (await request.json()) as { message: string };
      log.asked.push(message);
      const times = log.asked.filter((asked) => asked === message).length;
      if (item.busy || (/busy/i.test(message) && times === 1)) return error(409, "conversation_busy", "Busy");
      if (/rate limit/i.test(message) && times === 1) return error(429, "rate_limited", "Too many requests", { "Retry-After": "2" });
      if (/quota/i.test(message)) return error(429, "provider_quota", "Quota reached");
      if (/unavailable/i.test(message)) return error(503, "provider_unavailable", "Unavailable");
      item.busy = true;
      item.updated_at = now();
      item.messages.push({ role: "user", text: message, answer: null });
      return new HttpResponse(eventStream(item, message, times), { headers: { "Content-Type": "text/event-stream" } });
    })),
    http.get(`${base}/collections`, signedIn(() =>
      HttpResponse.json([
        { id: "bukhari", name: "Sahih al-Bukhari", count: 7585 },
        { id: "muslim", name: "Sahih Muslim", count: 7370 },
        { id: "abudawud", name: "Sunan Abi Dawud", count: 5274 },
        { id: "tirmidhi", name: "Jami at-Tirmidhi", count: 3989 },
        { id: "nasai", name: "Sunan an-Nasai", count: 5683 },
        { id: "ibnmajah", name: "Sunan Ibn Majah", count: 4342 },
      ]),
    )),
    http.get(`${base}/hadiths/:collection/:number`, signedIn(({ params }) => {
      const { collection, number } = params;
      if (collection === "muslim" && number === "8") {
        return HttpResponse.json([EXACT, hadith({ hadith_id: "internal:muslim:8b", citation: "Sahih Muslim 8b", text_ur: null })]);
      }
      const all = [...Object.values(HADITHS), EXACT, LONG];
      const found = all.find((item) => item.hadith_id === `internal:${String(collection)}:${String(number)}`);
      return found ? HttpResponse.json([found]) : error(404, "not_found", "Hadith not found");
    })),
  ];

  function eventStream(item: Conversation, question: string, times: number): ReadableStream<Uint8Array> {
    const encoder = new TextEncoder();
    const stopped = new AbortController();
    const answer = answerFor(question);
    const slow = /very slow/i.test(question) ? 60 : /slow/i.test(question) ? 12 : 1;
    return new ReadableStream({
      async start(controller) {
        const send = async (event: string, data: unknown, pause = 1) => {
          if (stopped.signal.aborted) return;
          // The real backend escapes every letter that is not ASCII.
          const json = JSON.stringify(data).replace(/[\u0080-\uffff]/g, (letter) => `\\u${letter.charCodeAt(0).toString(16).padStart(4, "0")}`);
          controller.enqueue(encoder.encode(`event: ${event}\ndata: ${json}\n\n`));
          if (stepMs > 0) await wait(stepMs * pause * slow, stopped.signal);
        };
        const close = () => {
          item.busy = false;
          if (!stopped.signal.aborted) controller.close();
        };
        await send("status", { status: "understanding" });
        await send("status", { status: "searching" }, 2);
        if (/unknown status/i.test(question)) await send("status", { status: "a new stage" }, 3);
        await send("status", { status: "checking hadiths" }, 2);
        if (/retry search/i.test(question)) {
          await send("status", { status: "searching again" }, 2);
          await send("status", { status: "checking hadiths" }, 2);
        }
        if (/fail/i.test(question) && times === 1) {
          await send("error", { code: "internal_error", message: "Something failed" });
          return close();
        }
        if (/drop/i.test(question) && times === 1) return close();
        if (answer.hadiths.length > 0) {
          await send("status", { status: "writing" });
          // Like the real backend, the hadiths are sent as soon as they are chosen.
          await send("hadiths", answer.hadiths, 0);
        }
        // The text leaves the real backend only after it was checked.
        await send("status", { status: "verifying" }, 2);
        for (const [index, statement] of answer.answer.entries()) {
          for (const word of statement.text.split(/(?<= )/)) await send("token", { statement: index, text: word }, 0.2);
        }
        if (stopped.signal.aborted) return;
        item.messages.push({ role: "assistant", text: null, answer });
        item.updated_at = now();
        await send("hadiths", answer.hadiths, 0);
        await send("notices", answer.notices, 0);
        await send("done", answer, 0);
        close();
      },
      cancel() {
        log.cancelled++;
        item.busy = false;
        stopped.abort();
      },
    });
  }

  return { handlers, log, expireAccessTokens: () => access.clear() };
}
