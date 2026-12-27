import { QueryClientProvider, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { AppProviders, createQueryClient } from "@/components/app/AppProviders";
import { FollowUp } from "@/components/chat/FollowUp";
import { Thread } from "@/components/chat/Thread";
import { keys } from "@/lib/api/client";
import { reportSession } from "@/lib/auth/sessionEvents";
import { forgetAllStreams, progressOf, useStreams } from "@/lib/chat/streams";
import { takeQuestion } from "@/lib/pendingQuestion";
import { createBackend, type FakeBackend } from "@tests/fixtures/backend";
import { EXACT, HADITHS } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";
import en from "@messages/en.json";
import ur from "@messages/ur.json";

const router = { push: vi.fn(), replace: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() };
let id: string;
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => `/chat/${id}` }));

const API = `${window.location.origin}/api`;
const server = setupServer();
let backend: FakeBackend;
let client: QueryClient;

function useBackend(stepMs: number) {
  backend = createBackend({ base: API, stepMs, alwaysUser: "reader@example.com" });
  server.use(...backend.handlers);
}
async function newConversation() {
  const created = await fetch(`${API}/conversations`, { method: "POST", body: JSON.stringify({ title: "[FIXTURE TITLE]" }) });
  id = ((await created.json()) as { id: string }).id;
}

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(async () => {
  useBackend(4);
  client = createQueryClient();
  await newConversation();
  Object.values(router).forEach((mock) => mock.mockClear());
});
afterEach(() => {
  forgetAllStreams();
  sessionStorage.clear();
  server.resetHandlers();
});
afterAll(() => server.close());

const thread = (locale: "en" | "ur" = "en") =>
  renderApp(
    <QueryClientProvider client={client}>
      <Thread id={id} />
    </QueryClientProvider>,
    { locale },
  );

const field = (text = en) => screen.findByRole("textbox", { name: text.book.followUp });
async function ask(question: string) {
  await userEvent.type(await field(), `${question}{Enter}`);
}
const leaf = (status: string) => document.querySelector<HTMLElement>(`[data-answer-status="${status}"]`);
async function answered(status: string): Promise<HTMLElement> {
  await waitFor(() => expect(leaf(status)).not.toBeNull(), { timeout: 4000 });
  return leaf(status) as HTMLElement;
}
const card = (citation: string) => screen.getByRole("region", { name: citation });

describe("every kind of answer", () => {
  it("answered: each explanation stands beside the first hadith it rests on", async () => {
    thread();
    await ask("patience");
    const page = await answered("answered");
    expect(page.querySelector(".label p")).toHaveTextContent("Three hadiths fit this question");
    const rows = [...page.querySelectorAll<HTMLElement>("[data-row]")];
    expect(rows.map((row) => row.querySelector("[data-citation]")?.getAttribute("data-citation"))).toEqual([HADITHS.sahihByCollection, HADITHS.sahih, HADITHS.daif].map(({ citation }) => citation));
    const second = within(rows[1] as HTMLElement).getByRole("button", { name: "[FIXTURE STATEMENT TWO]" });
    expect(second).toHaveAccessibleDescription(expect.stringContaining(HADITHS.sahih.citation));
    // One line of red ink for every citation: one of the first statement, two of the second.
    expect(page.querySelectorAll("svg path").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText("[FIXTURE NOTICE: NOT A RULING]")).toBeVisible();
    expect(screen.getByText(en.book.made)).toBeVisible();
    expect(document.body.textContent).not.toContain("internal:");
  });

  it("shows every hadith in full, exactly as the API sent it, without a click", async () => {
    thread();
    await ask("every grade");
    await answered("answered");
    const exact = card(EXACT.citation);
    expect(exact.querySelector("[data-hadith-text=ar]")?.textContent).toBe(EXACT.text_ar);
    expect(exact.querySelector("[data-hadith-text=en]")?.textContent).toBe(EXACT.text_en);
    for (const { citation, text_en } of Object.values(HADITHS)) expect(card(citation).querySelector("[data-hadith-text=en]")?.textContent).toBe(text_en);
    expect(document.querySelector("details, [data-hadith-text][hidden]")).toBeNull();
  });

  it("says every authenticity in words, and warns before a weak or fabricated hadith", async () => {
    thread();
    await ask("every grade");
    const page = await answered("answered");
    for (const label of [en.book.sahih, en.book.hasan, en.book.daif, en.book.differ, en.book.mawdu, en.book.ungraded]) expect(within(page).getAllByText(label).length).toBeGreaterThan(0);
    expect(card(HADITHS.mawdu.citation).textContent?.startsWith(en.book.mawduWarning)).toBe(true);
    expect(card(HADITHS.daif.citation).textContent?.startsWith("Weak (da’if), according to [FIXTURE SCHOLAR B]")).toBe(true);
  });

  it("keeps further hadiths behind a button", async () => {
    thread();
    await ask("patience");
    await answered("answered");
    expect(screen.queryByRole("region", { name: EXACT.citation })).toBeNull();
    const button = screen.getByRole("button", { name: "Show 1 more hadith" });
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(card(EXACT.citation).querySelector("[data-hadith-text=en]")?.textContent).toBe(EXACT.text_en);
    // Nothing explains it, so its circle stays empty.
    expect(card(EXACT.citation).querySelector(".mark.done")).toBeNull();
    expect(card(HADITHS.sahih.citation).querySelector(".mark.done")).not.toBeNull();
  });

  it("evidence_only: the backend's own words say why, and no explanation is shown", async () => {
    thread();
    await ask("evidence");
    const page = await answered("evidence_only");
    expect(screen.getAllByText("[FIXTURE NOTICE: ONLY HADITHS]")).toHaveLength(1);
    expect(page.querySelector("[data-note]")).toBeNull();
    expect(page.querySelector(".mark.done")).toBeNull();
    expect(within(page).getAllByRole("region")).toHaveLength(2);
    expect(screen.queryByText(en.book.made)).toBeNull();
  });

  it("not_found: says so once, fills no gap and offers a reference to try", async () => {
    thread();
    await ask("not found");
    const page = await answered("not_found");
    // The backend sends this sentence as the answer and as a notice.
    expect(screen.getAllByText("[FIXTURE BACKEND REPLY: NOTHING FOUND]")).toHaveLength(1);
    expect(page.querySelector("[data-citation]")).toBeNull();
    await userEvent.click(within(page).getByRole("button", { name: en.book.exampleReference }));
    await waitFor(() => expect(backend.log.asked).toEqual(["not found", en.book.exampleReference]));
  });

  it("needs_clarification: asks back and sends the reply as the next question", async () => {
    thread();
    await ask("clarify");
    await answered("needs_clarification");
    expect(screen.getByText("[FIXTURE BACKEND QUESTION]")).toBeVisible();
    await userEvent.type(screen.getByRole("textbox", { name: en.book.yourAnswer }), "patience{Enter}");
    await answered("answered");
    expect(backend.log.asked).toEqual(["clarify", "patience"]);
    // The earlier question cannot be answered a second time.
    expect(screen.queryByRole("textbox", { name: en.book.yourAnswer })).toBeNull();
  });

  it("general: says that it does not come from the collections", async () => {
    thread();
    await ask("general");
    await answered("general");
    expect(screen.getByText("[FIXTURE GENERAL ANSWER]")).toBeVisible();
    expect(screen.getByText(en.book.general)).toBeVisible();
  });

  it("speaks Urdu in the Urdu interface, and shows the Urdu translation", async () => {
    thread("ur");
    await userEvent.type(await field(ur), "patience{Enter}");
    await answered("answered");
    expect(screen.getAllByText(ur.book.daif).length).toBeGreaterThan(0);
    const weak = card(HADITHS.daif.citation);
    expect(weak.querySelector("[data-hadith-text=ur]")?.textContent).toBe(HADITHS.daif.text_ur);
    expect(weak.querySelector("[data-hadith-text=ur]")).toHaveAttribute("dir", "rtl");
    expect(weak.querySelector("[data-hadith-text=en]")).toBeNull();
  });

  it("shows tag-like text as text, in the question, the title and the answer", async () => {
    const evil = "<script>alert(1)</script>";
    await fetch(`${API}/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title: evil }) });
    thread();
    await userEvent.click(await field());
    await userEvent.paste(evil);
    await userEvent.keyboard("{Enter}");
    await answered("answered");
    expect(screen.getByText("<script>alert(1)</script> <img src=x onerror=alert(1)>")).toBeVisible();
    expect(screen.getByRole("heading", { level: 2, name: /You asked:\s*<script>/ })).toBeVisible();
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(evil));
    expect(document.querySelector("script, img")).toBeNull();
  });

  it("puts a follow-up on its own leaf below the first answer", async () => {
    thread();
    await ask("patience");
    await answered("answered");
    await ask("general");
    await answered("general");
    expect([...document.querySelectorAll("[data-turn]")].map((turn) => turn.getAttribute("data-answer-status"))).toEqual(["answered", "general"]);
    expect(await field()).toHaveValue("");
  });
});

describe("the three stages", () => {
  // Changes are painted once per frame, so here every stage lasts longer than a frame.
  beforeEach(async () => {
    useBackend(40);
    await newConversation();
  });

  function record() {
    const seen: string[] = [];
    const stop = useStreams.subscribe(({ streams }) => {
      const { text, step, made } = progressOf(streams[id]);
      const now = `${text} ${step} ${made}`;
      if (text !== null && seen.at(-1) !== now) seen.push(now);
    });
    return { seen, stop };
  }

  it("follow the events of the backend, back to searching when it searches again", async () => {
    thread();
    const { seen, stop } = record();
    await ask("retry search");
    await answered("answered");
    stop();
    expect(seen).toEqual(["unknown 0 0", "reading 0 0", "searching 1 0.34", "checking 2 0.72", "searching 1 0.34", "checking 2 0.72", "writing 2 0.72", "verifying 3 1", "done 3 1"]);
  });

  it("are said in a polite live region, also a stage the page does not know", async () => {
    thread();
    const live = document.querySelector<HTMLElement>("[data-announce]");
    expect(live).toHaveAttribute("role", "status");
    const words = new Set<string>();
    const observer = new MutationObserver(() => words.add(live?.textContent ?? ""));
    if (live) observer.observe(live, { childList: true, characterData: true, subtree: true });
    await ask("unknown status");
    await answered("answered");
    observer.disconnect();
    for (const text of [en.book.searching, en.status.unknown, en.book.checking, en.book.comparing]) expect(words).toContain(text);
    expect(live?.isConnected).toBe(true);
  });

  it("carry a dot only when they are done", async () => {
    thread();
    await ask("slow slow");
    const list = await screen.findByRole("list");
    await waitFor(() => expect(list.querySelector("[aria-current=step]")).toHaveTextContent(en.book.checking), { timeout: 4000 });
    const marks = [...list.querySelectorAll("li")].map((stage) => stage.querySelector(".mark.done") !== null);
    expect(marks).toEqual([true, false, false]);
  });
});

describe("when something goes wrong", () => {
  it("waits as long as the backend asks, then allows another try", async () => {
    thread();
    await ask("rate limit");
    const again = await screen.findByRole("button", { name: en.common.tryAgain });
    expect(again).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Too many requests. Try again in 2 seconds.");
    await waitFor(() => expect(again).toBeEnabled(), { timeout: 3500 });
    await userEvent.click(again);
    await answered("answered");
  });

  it.each([["busy", en.errors.busy], ["quota", en.errors.quota], ["unavailable", en.errors.unavailable], ["fail", en.book.failedBody]])("%s: explains it and keeps the question", async (question, message) => {
    thread();
    await ask(question);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(en.book.failed);
    expect(alert).toHaveTextContent(message);
    expect(screen.getByRole("heading", { level: 2, name: new RegExp(`You asked:\\s*${question}`) })).toBeVisible();
  });

  it("asks again after a dropped connection only when there is no answer yet", async () => {
    thread();
    await ask("drop this");
    expect(await screen.findByRole("alert")).toHaveTextContent(en.book.failedBody);
    expect(backend.log.asked).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: en.common.tryAgain }));
    await answered("answered");
    expect(backend.log.asked).toHaveLength(2);
    // The backend stored the question twice, but it is shown once.
    await act(() => client.invalidateQueries({ queryKey: keys.conversation(id) }));
    expect(screen.getAllByRole("heading", { level: 2, name: /You asked:\s*drop this/ })).toHaveLength(1);
  });

  it("finds an answer that was finished although the connection was lost, without asking twice", async () => {
    server.use(
      http.post(`${API}/conversations/:id/messages/stream`, async ({ request }) => {
        // The backend answers and stores everything, but the browser only sees the beginning.
        const stream = backend.handlers.find(({ info }) => info.header.endsWith("/messages/stream"));
        const reply = await stream?.run({ request, requestId: "lost" });
        await reply?.response?.text();
        return new HttpResponse('event: status\ndata: {"status":"searching"}\n\n', { headers: { "Content-Type": "text/event-stream" } });
      }),
    );
    thread();
    await ask("patience");
    await answered("answered");
    expect(backend.log.asked).toHaveLength(1);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stops when asked, tells the backend and offers to ask again", async () => {
    thread();
    await ask("slow slow");
    await userEvent.click(await screen.findByRole("button", { name: en.chat.stop }));
    expect(await screen.findByText(en.status.stopped)).toBeVisible();
    await waitFor(() => expect(backend.log.cancelled).toBe(1));
    expect(screen.getByRole("button", { name: en.chat.askAgain })).toBeEnabled();
  });
});

describe("conversations and session", () => {
  it("says plainly that a conversation does not exist", async () => {
    id = crypto.randomUUID();
    thread();
    expect(await screen.findByRole("alert")).toHaveTextContent(en.chat.conversationMissing);
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("keeps the question for after signing in when the session has ended", async () => {
    renderApp(<AppProviders><Thread id={id} /></AppProviders>);
    server.use(http.post(`${API}/conversations/:id/messages/stream`, () => HttpResponse.json({ error: { code: "unauthorized", message: "" } }, { status: 401 })));
    await ask("patience");
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/login?ended=1&next=${encodeURIComponent(`/chat/${id}`)}`));
    expect(takeQuestion("another conversation")).toBeNull();
    expect(takeQuestion(id)).toBe("patience");
  });

  it("throws away everything it holds when somebody signs out", async () => {
    let held: QueryClient | undefined;
    function Spy() {
      const own = useQueryClient();
      useEffect(() => void (held = own), [own]);
      return null;
    }
    renderApp(<AppProviders><Spy /><Thread id={id} /></AppProviders>);
    await ask("patience");
    await answered("answered");
    expect(held?.getQueryData(keys.conversation(id))).toBeDefined();
    act(() => reportSession("signedOut"));
    expect(held?.getQueryData(keys.conversation(id))).toBeUndefined();
    expect(useStreams.getState().streams).toEqual({});
    expect(router.replace).toHaveBeenCalledWith("/");
  });
});

describe("follow-up field", () => {
  function bar(running = false) {
    const onAsk = vi.fn();
    const onStop = vi.fn();
    renderApp(<FollowUp many running={running} covered={false} onAsk={onAsk} onStop={onStop} />);
    return { onAsk, onStop };
  }

  it("sends with Enter, once, and nothing when it is empty", async () => {
    const { onAsk } = bar();
    await userEvent.type(await field(), "   {Enter}");
    expect(onAsk).not.toHaveBeenCalled();
    await userEvent.type(await field(), " one {Enter}");
    expect(onAsk).toHaveBeenCalledExactlyOnceWith("one");
    expect(await field()).toHaveValue("");
  });

  it("cannot hold more than the backend accepts", async () => {
    bar();
    expect(await field()).toHaveAttribute("maxlength", "4000");
  });

  it("offers Stop while an answer is on its way, and Enter does nothing", async () => {
    const { onAsk, onStop } = bar(true);
    await userEvent.type(await field(), "next{Enter}");
    expect(onAsk).not.toHaveBeenCalled();
    expect(await field()).toHaveValue("next");
    await userEvent.click(screen.getByRole("button", { name: en.chat.stop }));
    expect(onStop).toHaveBeenCalledOnce();
  });
});
