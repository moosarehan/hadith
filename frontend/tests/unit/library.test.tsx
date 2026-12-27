import { QueryClientProvider } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setupServer } from "msw/node";
import { afterAll, beforeAll, beforeEach, expect, it, vi } from "vitest";

import { createQueryClient } from "@/components/app/AppProviders";
import { ConversationList } from "@/components/chat/ConversationList";
import { Collections } from "@/components/collections/Collections";
import { HadithPage } from "@/components/hadith/HadithPage";
import { createBackend } from "@tests/fixtures/backend";
import { EXACT, HADITHS } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";
import en from "@messages/en.json";

const router = { push: vi.fn(), refresh: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const API = `${window.location.origin}/api`;
const server = setupServer(...createBackend({ base: API, alwaysUser: "reader@example.com" }).handlers);
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => router.push.mockClear());
afterAll(() => server.close());

const show = (page: React.ReactNode) => renderApp(<QueryClientProvider client={createQueryClient()}>{page}</QueryClientProvider>);

it("shows every narration that carries the same number, each with its own label", async () => {
  show(<HadithPage collection="muslim" number="8" />);
  const cards = await screen.findAllByRole("article");
  expect(cards.map((card) => card.getAttribute("aria-label"))).toEqual(["Sahih Muslim 8a", "Sahih Muslim 8b"]);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Sahih Muslim 8");
  expect(screen.getByText(/2 narrations have this number\./)).toBeVisible();
  for (const card of cards) expect(within(card).getByText(en.authenticity.sahih_by_collection)).toBeVisible();
  expect(cards[0]?.querySelector("[data-hadith-text]")?.textContent).toBe(EXACT.text_en);
  await userEvent.click(screen.getByRole("radio", { name: en.hadith.urdu }));
  expect(cards[1]).toHaveTextContent(en.hadith.missingUrdu);
});

it("shows a fabricated hadith with its warning in plain sight", async () => {
  const [, collection = "", number = ""] = HADITHS.mawdu.hadith_id.split(":");
  show(<HadithPage collection={collection} number={number} />);
  const card = await screen.findByRole("article");
  expect(within(card).getByText(en.authenticity.mawdu)).toBeVisible();
  expect(card.querySelector("details, [hidden]")).toBeNull();
});

it("says plainly that a number does not exist", async () => {
  show(<HadithPage collection="bukhari" number="999999" />);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(en.hadith.notFoundTitle);
  expect(screen.getByRole("alert")).toHaveTextContent("Sahih al-Bukhari has no hadith numbered 999999 in this dataset.");
});

it("shows the real counts, and opens a hadith by its number", async () => {
  show(<Collections />);
  await userEvent.click(await screen.findByRole("button", { name: "Sahih Muslim 7,370 hadiths. Look up a hadith in Sahih Muslim" }));
  const number = screen.getByRole("textbox", { name: en.collections.numberLabel });
  expect(number).toHaveFocus();
  expect(screen.getByRole("combobox")).toHaveValue("muslim");
  await userEvent.type(number, "x{Enter}");
  expect(screen.getByRole("alert")).toHaveTextContent(en.collections.numberInvalid);
  expect(router.push).not.toHaveBeenCalled();
  await userEvent.clear(number);
  await userEvent.type(number, "8A{Enter}");
  expect(router.push).toHaveBeenCalledWith("/hadith/muslim/8a");
});

it("loads more conversations, renames one and deletes one after asking", async () => {
  vi.stubGlobal("IntersectionObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  const ids: string[] = [];
  for (let index = 0; index < 35; index++) {
    const created = await fetch(`${API}/conversations`, { method: "POST", body: JSON.stringify({ title: `[TITLE ${index}]` }) });
    ids.push(((await created.json()) as { id: string }).id);
  }
  show(<div data-sidebar><ConversationList activeId={ids[34] ?? null} /></div>);
  expect(await screen.findByRole("link", { name: "[TITLE 34]" })).toHaveAttribute("aria-current", "page");
  expect(screen.queryByRole("link", { name: "[TITLE 0]" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: en.chat.loadMore }));
  expect(await screen.findByRole("link", { name: "[TITLE 0]" })).toBeVisible();

  await userEvent.click(screen.getByRole("button", { name: "Options for [TITLE 34]" }));
  await userEvent.click(await screen.findByRole("menuitem", { name: en.chat.rename }));
  const name = await screen.findByRole("textbox", { name: en.chat.renameLabel });
  await userEvent.clear(name);
  await userEvent.type(name, "{Enter}");
  expect(screen.getByText(en.chat.renameEmpty)).toBeVisible();
  await userEvent.type(name, "New name{Enter}");
  expect(await screen.findByRole("link", { name: "New name" })).toBeVisible();
  await waitFor(() => expect(screen.getByRole("button", { name: "Options for New name" })).toHaveFocus());

  await userEvent.click(screen.getByRole("button", { name: "Options for New name" }));
  await userEvent.click(await screen.findByRole("menuitem", { name: en.chat.delete }));
  expect(await screen.findByRole("alertdialog")).toHaveTextContent("“New name” and all its answers will be deleted. This cannot be undone.");
  await userEvent.click(screen.getByRole("button", { name: en.chat.delete }));
  await waitFor(() => expect(screen.queryByRole("link", { name: "New name" })).toBeNull());
  expect(router.push).toHaveBeenCalledWith("/chat");
});
