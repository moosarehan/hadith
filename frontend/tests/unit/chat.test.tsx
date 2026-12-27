import { QueryClientProvider, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";

import { AppProviders, createQueryClient } from "@/components/app/AppProviders";
import { ChatShell } from "@/components/chat/ChatShell";
import { NewChat } from "@/components/chat/NewChat";
import { QuestionBar } from "@/components/chat/QuestionBar";
import { Thread } from "@/components/chat/Thread";
import { keys } from "@/lib/api/client";
import { reportSession } from "@/lib/auth/sessionEvents";
import { forgetAllStreams, useStreams } from "@/lib/chat/streams";
import { keepQuestion, takeQuestion } from "@/lib/pendingQuestion";
import { useScene } from "@/scene/sceneStore";
import { createBackend, type FakeBackend } from "@tests/fixtures/backend";
import { EXACT, HADITHS } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";
import en from "@messages/en.json";
import ur from "@messages/ur.json";

const router = { push: vi.fn(), replace: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() };
let params: { id?: string } = {};
vi.mock("next/navigation", () => ({ useRouter: () => router, useParams: () => params, usePathname: () => `/chat/${params.id ?? ""}` }));

const API = `${window.location.origin}/api`;
const server = setupServer();
let backend: FakeBackend;
let client: QueryClient;
let id: string;

function useBackend(stepMs: number) {
  backend = createBackend({ base: API, stepMs, alwaysUser: "reader@example.com" });
  server.use(...backend.handlers);
}
async function newConversation() {
  const created = await fetch(`${API}/conversations`, { method: "POST", body: JSON.stringify({ title: "[FIXTURE TITLE]" }) });
  id = ((await created.json()) as { id: string }).id;
  params = { id };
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
      <ChatShell>
        <Thread id={id} />
      </ChatShell>
    </QueryClientProvider>,
    { locale },
  );

const field = () => screen.getByRole("textbox", { name: en.chat.questionLabel });
async function ask(question: string) {
  await userEvent.type(field(), `${question}{Enter}`);
}
const answered = (status: string) => waitFor(() => expect(document.querySelector(`[data-answer-status="${status}"]`)).not.toBeNull(), { timeout: 4000 });

/** The sources stand beside the answer on wide screens only. */
function wideScreen() {
  const spy = vi.spyOn(window, "matchMedia").mockImplementation((media) => ({ matches: /min-width/.test(media), media, addEventListener: () => {}, removeEventListener: () => {} }) as unknown as MediaQueryList);
  onTestFinished(() => spy.mockRestore());
}

describe("every kind of answer", () => {
  it("answered: statements, small links with authenticity, notices and sources", async () => {
    thread();
    await ask("patience");
    await answered("answered");
    expect(screen.getByText("[FIXTURE STATEMENT TWO]")).toBeVisible();
    expect(screen.getByText("[FIXTURE NOTICE: NOT A RULING]")).toBeVisible();
    expect(screen.getAllByRole("button", { name: `Open Sunan Ibn Majah 3, ${en.authenticity.daif}` }).length).toBeGreaterThan(0);
    // Without a click, the weak hadith already carries its warning in words.
    expect(within(screen.getByRole("list", { name: en.answer.sourcesUsed })).getByText(en.authenticity.daif)).toBeVisible();
    expect(document.body.textContent).not.toContain("internal:");
  });

  it("keeps further hadiths behind a button", async () => {
    thread();
    await ask("patience");
    await answered("answered");
    expect(screen.queryByRole("list", { name: en.answer.sourcesOther })).toBeNull();
    const button = screen.getByRole("button", { name: "Show 1 more hadith" });
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(within(screen.getByRole("list", { name: en.answer.sourcesOther })).getAllByRole("button")).toHaveLength(1);
  });

  it("shows every authenticity in words without a click", async () => {
    thread();
    await ask("every grade");
    await answered("answered");
    const list = within(screen.getByRole("list", { name: en.answer.sourcesUsed }));
    for (const label of Object.values(en.authenticity)) expect(list.getAllByText(label).length).toBeGreaterThan(0);
  });

  it("evidence_only: says that there is no verified explanation, and lists the hadiths", async () => {
    thread();
    await ask("evidence");
    await answered("evidence_only");
    // The backend's notice says it. The page does not say the same thing twice.
    expect(screen.getByText("[FIXTURE NOTICE: ONLY HADITHS]")).toBeVisible();
    expect(screen.queryByText(en.answer.evidenceOnly)).toBeNull();
    expect(screen.queryByRole("list", { name: en.answer.sourcesUsed })).toBeNull();
    expect(screen.getByRole("list", { name: en.answer.found })).toBeVisible();
  });

  it("not_found: hadiths of an earlier answer are not left standing as its sources", async () => {
    wideScreen();
    thread();
    await ask("patience");
    await answered("answered");
    expect(screen.queryByText(en.hadith.sourcesEmpty)).toBeNull();
    await ask("not found");
    await answered("not_found");
    expect(await screen.findByText(en.hadith.sourcesEmpty)).toBeInTheDocument();
  });

  it("not_found: says so once, suggests what to do and fills no gap", async () => {
    thread();
    await ask("not found");
    await answered("not_found");
    expect(screen.getByText(en.status.notFound)).toBeVisible();
    expect(screen.queryByText(en.answer.notFound)).toBeNull();
    expect(screen.getByText(en.answer.notFoundHelp)).toBeVisible();
    // The backend sends this sentence as the answer and as a notice.
    expect(screen.getAllByText("[FIXTURE BACKEND REPLY: NOTHING FOUND]")).toHaveLength(1);
    expect(screen.queryByRole("list", { name: en.answer.sourcesUsed })).toBeNull();
    expect(useScene.getState().star).toBe("notFound");
  });

  it("needs_clarification: shows the question and puts the cursor in the field", async () => {
    thread();
    await ask("clarify");
    act(() => field().blur());
    await answered("needs_clarification");
    expect(screen.getByText("[FIXTURE BACKEND QUESTION]")).toBeVisible();
    await waitFor(() => expect(field()).toHaveFocus());
  });

  it("general: says that it does not come from the collections", async () => {
    thread();
    await ask("general");
    await answered("general");
    expect(screen.getByText("[FIXTURE GENERAL ANSWER]")).toBeVisible();
    expect(screen.getByText(en.answer.general)).toBeVisible();
  });

  it("speaks Urdu in the Urdu interface", async () => {
    thread("ur");
    await userEvent.type(screen.getByRole("textbox", { name: ur.chat.questionLabel }), "evidence{Enter}");
    await answered("evidence_only");
    expect(screen.getByRole("list", { name: ur.answer.found })).toBeVisible();
    expect(screen.getAllByText(ur.authenticity.daif).length).toBeGreaterThan(0);
  });

  it("shows tag-like text as text, in the question, the title and the answer", async () => {
    const evil = "<script>alert(1)</script>";
    await fetch(`${API}/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title: evil }) });
    thread();
    await userEvent.click(field());
    await userEvent.paste(evil);
    await userEvent.keyboard("{Enter}");
    await answered("answered");
    expect(screen.getByText("<script>alert(1)</script> <img src=x onerror=alert(1)>")).toBeVisible();
    expect(screen.getByRole("heading", { level: 2, name: /You asked:\s*<script>/ })).toBeVisible();
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(evil));
    expect(document.querySelector("script, img")).toBeNull();
  });
});

describe("the working star", () => {
  // Changes are painted once per frame, so here every stage lasts longer than a frame.
  beforeEach(async () => {
    useBackend(40);
    await newConversation();
  });

  function recordStar() {
    const seen: string[] = [];
    const stop = useScene.subscribe((now, before) => {
      if (now.star !== before.star) seen.push(now.star);
    });
    return { seen, stop };
  }

  it("follows the events of the backend, back to searching when it searches again", async () => {
    thread();
    const { seen, stop } = recordStar();
    await ask("retry search");
    await answered("answered");
    await waitFor(() => expect(seen.at(-1)).toBe("done"));
    stop();
    expect(seen).toEqual(["searching", "checking", "searching", "checking", "verifying", "done"]);
  });

  it("says what is happening in a polite live region, also for a stage it does not know", async () => {
    thread();
    const live = document.querySelector<HTMLElement>("p[data-status]");
    expect(live).toHaveAttribute("role", "status");
    const words = new Set<string>();
    const observer = new MutationObserver(() => words.add(live?.textContent ?? ""));
    if (live) observer.observe(live, { childList: true, characterData: true, subtree: true });
    await ask("unknown status");
    await answered("answered");
    observer.disconnect();
    for (const text of [en.status.searching, en.status.unknown, en.status.checking, en.status.verifying]) expect(words).toContain(text);
    expect(live?.isConnected).toBe(true);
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

  it.each([["busy", en.errors.busy], ["quota", en.errors.quota], ["unavailable", en.errors.unavailable], ["fail", en.errors.generic]])("%s: explains it and keeps the question", async (question, message) => {
    thread();
    await ask(question);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("heading", { level: 2, name: new RegExp(`You asked:\\s*${question}`) })).toBeVisible();
    expect(useScene.getState().star).toBe("error");
  });

  it("asks again after a dropped connection only when there is no answer yet", async () => {
    thread();
    await ask("drop this");
    expect(await screen.findByRole("alert")).toHaveTextContent(en.errors.dropped);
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

describe("sources beside the answer", () => {
  beforeEach(() => {
    wideScreen();
  });

  it("opens and marks the chosen hadith, with its text exactly as the API sent it", async () => {
    thread();
    await ask("every grade");
    await answered("answered");
    await userEvent.click(screen.getAllByRole("button", { name: /^Open Sahih Muslim 8a,/ })[0] as HTMLElement);
    const card = screen.getByRole("article", { name: EXACT.citation });
    expect(card).toHaveAttribute("data-highlighted", "true");
    expect(card).toHaveFocus();
    expect(card.querySelector("[data-hadith-text]")?.textContent).toBe(EXACT.text_en);
    await userEvent.click(screen.getByRole("radio", { name: en.hadith.arabic }));
    expect(card.querySelector("[data-hadith-text]")?.textContent).toBe(EXACT.text_ar);
    await userEvent.keyboard("{Escape}");
    const disputed = screen.getByRole("article", { name: HADITHS.disputed.citation });
    await userEvent.click(screen.getByRole("radio", { name: en.hadith.urdu }));
    expect(disputed).toHaveTextContent(en.hadith.missingUrdu);
    expect(disputed).toHaveTextContent("[FIXTURE SCHOLAR B]");
  });
});

describe("conversations and session", () => {
  it("starts a conversation named after the first question", async () => {
    params = {};
    renderApp(<QueryClientProvider client={client}><NewChat /></QueryClientProvider>);
    await userEvent.click(screen.getByRole("button", { name: en.chat.exampleTwo }));
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    const list = (await (await fetch(`${API}/conversations`)).json()) as { items: { title: string }[] };
    expect(list.items.map(({ title }) => title)).toContain(en.chat.exampleTwo);
    expect(backend.log.asked).toEqual([en.chat.exampleTwo]);
  });

  it("asks a question from the start page exactly once", async () => {
    params = {};
    keepQuestion("patience");
    renderApp(<QueryClientProvider client={client}><NewChat /></QueryClientProvider>);
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    expect(backend.log.asked).toEqual(["patience"]);
    expect(takeQuestion()).toBeNull();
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

describe("question field", () => {
  function bar(props: Partial<Parameters<typeof QuestionBar>[0]> = {}) {
    const onAsk = vi.fn();
    const onStop = vi.fn();
    renderApp(<QuestionBar placeholder="" running={false} onAsk={onAsk} onStop={onStop} {...props} />);
    return { onAsk, onStop };
  }

  it("sends with Enter and starts a new line with Shift and Enter", async () => {
    const { onAsk } = bar();
    await userEvent.type(field(), "one{Shift>}{Enter}{/Shift}two{Enter}");
    expect(onAsk).toHaveBeenCalledExactlyOnceWith("one\ntwo");
    expect(field()).toHaveValue("");
  });

  it("does not send while a word is being composed", () => {
    const { onAsk } = bar();
    fireEvent.change(field(), { target: { value: "سوال" } });
    fireEvent.keyDown(field(), { key: "Enter", isComposing: true });
    fireEvent.keyDown(field(), { key: "Enter", keyCode: 229 });
    expect(onAsk).not.toHaveBeenCalled();
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onAsk).toHaveBeenCalledOnce();
  });

  it("mentions the limit only near the end and never sends too much", () => {
    const { onAsk } = bar();
    const type = (length: number) => fireEvent.change(field(), { target: { value: "a".repeat(length) } });
    type(3000);
    expect(screen.queryByText(/left|too long/)).toBeNull();
    type(3990);
    expect(screen.getByText("10 characters left")).toBeVisible();
    type(4001);
    expect(screen.getByText("1 character too long")).toBeVisible();
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onAsk).not.toHaveBeenCalled();
    type(4000);
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onAsk).toHaveBeenCalledOnce();
  });

  it("offers Stop while an answer is on its way, and Enter does nothing", async () => {
    const { onAsk, onStop } = bar({ running: true });
    await userEvent.type(field(), "next{Enter}");
    expect(onAsk).not.toHaveBeenCalled();
    expect(field()).toHaveValue("next");
    await userEvent.click(screen.getByRole("button", { name: en.chat.stop }));
    expect(onStop).toHaveBeenCalledOnce();
  });
});
