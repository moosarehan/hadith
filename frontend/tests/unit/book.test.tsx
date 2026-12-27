import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setupServer } from "msw/node";
import { http, HttpResponse } from "msw";
import { act } from "react";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { AppProviders } from "@/components/app/AppProviders";
import { Stage } from "@/components/book/Stage";
import { useBook } from "@/components/book/store";
import { forgetAllStreams } from "@/lib/chat/streams";
import { keepQuestion, takeQuestion } from "@/lib/pendingQuestion";
import { createBackend, type FakeBackend } from "@tests/fixtures/backend";
import { withApp } from "@tests/render";
import { render } from "@testing-library/react";
import en from "@messages/en.json";

const router = { push: vi.fn(), refresh: vi.fn(), replace: vi.fn() };
let pathname = "/";
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => pathname }));

const API = `${window.location.origin}/api`;
const server = setupServer();
let backend: FakeBackend;
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => {
  backend = createBackend({ base: API, stepMs: 30, alwaysUser: "reader@example.com" });
  server.use(...backend.handlers);
  Object.values(router).forEach((mock) => mock.mockReset());
});
afterEach(() => {
  forgetAllStreams();
  sessionStorage.clear();
  server.resetHandlers();
});
afterAll(() => server.close());

/** jsdom has no WebGL, so this is also the page of every computer without it. */
async function open(path: string, signedIn = true) {
  pathname = path;
  const app = () => withApp(<AppProviders><Stage signedIn={signedIn} /></AppProviders>);
  const view = render(app());
  await waitFor(() => expect(useBook.getState().status).toBe("flat"));
  const visit = (next: string) => {
    pathname = next;
    view.rerender(app());
  };
  return { ...view, visit };
}
const field = () => screen.findByRole("textbox", { name: en.book.label });
const askButton = () => screen.getByRole("button", { name: en.book.ask });

describe("start page without WebGL", () => {
  it("shows every word at once, without an opening to skip or replay", async () => {
    await open("/", false);
    expect(await field()).toBeEnabled();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Read the hadith");
    expect(document.documentElement).toHaveClass("flat", "lit");
    expect(document.getElementById("left")).toHaveClass("on");
    expect(screen.queryByRole("button", { name: en.book.skip })).toBeNull();
    expect(screen.queryByRole("button", { name: en.book.replay })).toBeNull();
  });

  it("keeps the question of a visitor and leads to signing in", async () => {
    await open("/", false);
    fireEvent.change(await field(), { target: { value: " Hadith about prayer " } });
    await userEvent.click(askButton());
    expect(router.push).toHaveBeenCalledWith("/login?next=%2Fchat");
    expect(takeQuestion()).toBe("Hadith about prayer");
    expect(backend.log.asked).toEqual([]);
  });

  it("an empty line asks the example that stands in it", async () => {
    await open("/", false);
    await userEvent.click(askButton());
    expect(takeQuestion()).toBe("Hadith about patience");
  });
});

describe("the first question", () => {
  it("is asked once, shows the real stages and opens its own page", async () => {
    const { visit } = await open("/chat");
    await userEvent.type(await field(), "Hadith about patience{Enter}");
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    const address = router.push.mock.calls[0]?.[0] as string;
    expect(address).toMatch(/^\/chat\/[0-9a-f-]{36}$/);
    act(() => visit(address));
    const stage = document.getElementById("stage");
    await waitFor(() => expect(stage).toHaveTextContent(en.book.checking));
    expect(useBook.getState().view).toBe("checking");
    await waitFor(() => expect(useBook.getState().view).toBe("reading"), { timeout: 4000 });
    expect(backend.log.asked).toEqual(["Hadith about patience"]);
    const list = (await (await fetch(`${API}/conversations`)).json()) as { items: { title: string }[] };
    expect(list.items.map(({ title }) => title)).toEqual(["Hadith about patience"]);
  });

  it("that waited for signing in is asked by itself, once", async () => {
    keepQuestion("patience");
    await open("/chat");
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(backend.log.asked).toEqual(["patience"]));
    expect(takeQuestion()).toBeNull();
  });

  it("stays on the page when it cannot be asked, and can be tried again", async () => {
    server.use(http.post(`${API}/conversations`, () => HttpResponse.json({ error: { code: "internal_error", message: "" } }, { status: 500 }), { once: true }));
    await open("/chat");
    await userEvent.type(await field(), "patience{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(en.book.failed);
    expect(router.push).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: en.common.tryAgain }));
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
  });

  it("can be stopped", async () => {
    const { visit } = await open("/chat");
    await userEvent.type(await field(), "very slow{Enter}");
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
    act(() => visit(router.push.mock.calls[0]?.[0] as string));
    await userEvent.click(await screen.findByRole("button", { name: en.chat.stop }));
    await waitFor(() => expect(backend.log.cancelled).toBe(1));
    await waitFor(() => expect(useBook.getState().view).toBe("reading"));
  });
});

describe("the shelf", () => {
  const volume = (name: RegExp) => screen.findByRole("button", { name });

  it("shows the counts of the backend, and opens a hadith by its number", async () => {
    await open("/collections");
    await userEvent.click(await volume(/^Sahih Muslim\s*7,370 hadiths$/));
    const card = await screen.findByRole("complementary", { name: "Sahih Muslim" });
    expect(card).toHaveTextContent("Muslim ibn al-Hajjaj");
    expect(card).toHaveTextContent("7,370");
    const number = within(card).getByRole("textbox", { name: en.book.goToNumber });
    await userEvent.type(number, "x{Enter}");
    expect(within(card).getByRole("alert")).toHaveTextContent(en.collections.numberInvalid);
    expect(number).toBeInvalid();
    expect(router.push).not.toHaveBeenCalled();
    await userEvent.clear(number);
    await userEvent.type(number, "8A{Enter}");
    expect(router.push).toHaveBeenCalledWith("/hadith/muslim/8a");
  });

  it("Escape puts the volume back, and then leaves the shelf", async () => {
    await open("/collections");
    const muslim = await volume(/^Sahih Muslim\s*7,370 hadiths$/);
    await userEvent.click(muslim);
    await screen.findByRole("complementary");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("complementary")).toBeNull();
    await waitFor(() => expect(muslim).toHaveFocus());
    await userEvent.keyboard("{Escape}");
    expect(router.push).toHaveBeenCalledWith("/chat");
  });
});
