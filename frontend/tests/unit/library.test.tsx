import { QueryClientProvider } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setupServer } from "msw/node";
import { afterAll, beforeAll, beforeEach, expect, it, vi } from "vitest";

import { createQueryClient } from "@/components/app/AppProviders";
import { HistoryDrawer } from "@/components/chat/HistoryDrawer";
import { HadithPage } from "@/components/hadith/HadithPage";
import { createBackend } from "@tests/fixtures/backend";
import { EXACT, HADITHS } from "@tests/fixtures/hadiths";
import { renderApp } from "@tests/render";
import en from "@messages/en.json";

const router = { push: vi.fn(), refresh: vi.fn(), replace: vi.fn() };
let pathname = "/";
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => pathname }));

const API = `${window.location.origin}/api`;
const server = setupServer(...createBackend({ base: API, alwaysUser: "reader@example.com" }).handlers);
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => router.push.mockClear());
afterAll(() => server.close());

const show = (page: React.ReactNode) => renderApp(<QueryClientProvider client={createQueryClient()}>{page}</QueryClientProvider>);

it("shows every narration that carries the same number, each with its own label", async () => {
  show(<HadithPage collection="muslim" number="8" />);
  const cards = await screen.findAllByRole("region");
  expect(cards.map((card) => card.getAttribute("aria-label"))).toEqual(["Sahih Muslim 8a", "Sahih Muslim 8b"]);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Sahih Muslim 8");
  expect(screen.getByText("Two hadiths share this number")).toBeVisible();
  expect(within(screen.getByRole("navigation", { name: en.book.withNumber })).getAllByRole("link").map((link) => link.textContent)).toEqual(["8a", "8b"]);
  expect(document.querySelectorAll("[data-authenticity=sahih_by_collection]")).toHaveLength(2);
  expect(cards[0]?.querySelector("[data-hadith-text=ar]")?.textContent).toBe(EXACT.text_ar);
  expect(cards[0]?.querySelector("[data-hadith-text=en]")?.textContent).toBe(EXACT.text_en);
});

it("changes the translation of every narration, also with the arrow keys, and remembers it", async () => {
  show(<HadithPage collection="muslim" number="8" />);
  const [first] = await screen.findAllByRole("radiogroup", { name: en.book.translation });
  await userEvent.click(within(first as HTMLElement).getByRole("radio", { name: "اردو" }));
  const cards = screen.getAllByRole("region");
  expect(cards[0]?.querySelector("[data-hadith-text=ur]")?.textContent).toBe(EXACT.text_ur);
  expect(cards[1]).toHaveTextContent(en.hadith.missingUrdu);
  expect(document.cookie).toContain("hl_text=ur");
  await userEvent.keyboard("{ArrowLeft}");
  expect(cards[0]?.querySelector("[data-hadith-text=en]")?.textContent).toBe(EXACT.text_en);
  expect(within(first as HTMLElement).getByRole("radio", { name: "English" })).toHaveFocus();
});

it("shows a fabricated hadith with its warning in plain sight", async () => {
  const [, collection = "", number = ""] = HADITHS.mawdu.hadith_id.split(":");
  show(<HadithPage collection={collection} number={number} />);
  const card = await screen.findByRole("region");
  expect(within(card).getByText(en.book.mawduWarning)).toBeVisible();
  expect(card.querySelector("details, [hidden]")).toBeNull();
});

it("says plainly that a number does not exist", async () => {
  show(<HadithPage collection="bukhari" number="999999" />);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(en.hadith.notFoundTitle);
  expect(screen.getByRole("alert")).toHaveTextContent("Sahih al-Bukhari has no hadith numbered 999999 in this dataset.");
});

it("lists earlier questions, loads more, renames one and deletes one after asking", async () => {
  const ids: string[] = [];
  for (let index = 0; index < 35; index++) {
    const created = await fetch(`${API}/conversations`, { method: "POST", body: JSON.stringify({ title: `[TITLE ${index}]` }) });
    ids.push(((await created.json()) as { id: string }).id);
  }
  pathname = `/chat/${ids[34]}`;
  const onClose = vi.fn();
  show(<HistoryDrawer onClose={onClose} />);
  const current = async (name: string) => (await screen.findByRole("link", { name })).closest("li") as HTMLElement;
  expect(await current("[TITLE 34]")).toHaveAttribute("aria-current", "page");
  // Only the question that is open can be renamed or deleted.
  expect(screen.getAllByRole("button", { name: en.chat.rename })).toHaveLength(1);
  expect(screen.queryByRole("link", { name: "[TITLE 0]" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: en.chat.loadMore }));
  expect(await screen.findByRole("link", { name: "[TITLE 0]" })).toBeVisible();

  await userEvent.click(within(await current("[TITLE 34]")).getByRole("button", { name: en.chat.rename }));
  const name = await screen.findByRole("textbox", { name: en.chat.renameLabel });
  await userEvent.clear(name);
  await userEvent.type(name, "{Enter}");
  expect(screen.getByText(en.chat.renameEmpty)).toBeVisible();
  await userEvent.type(name, "New name{Enter}");
  expect(await screen.findByRole("link", { name: "New name" })).toBeVisible();
  await waitFor(() => expect(within(screen.getByRole("dialog", { name: en.book.yourQuestions })).getByRole("button", { name: en.chat.rename })).toHaveFocus());

  await userEvent.click(within(await current("New name")).getByRole("button", { name: en.chat.delete }));
  const question = await screen.findByRole("alertdialog");
  expect(question).toHaveTextContent("“\u2068New name\u2069” and all its answers will be deleted. This cannot be undone.");
  await userEvent.click(within(question).getByRole("button", { name: en.chat.delete }));
  await waitFor(() => expect(screen.queryByRole("link", { name: "New name" })).toBeNull());
  expect(router.push).toHaveBeenCalledWith("/chat");
  expect(onClose).toHaveBeenCalled();
});
