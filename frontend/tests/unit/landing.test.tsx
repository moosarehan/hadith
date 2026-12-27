import { act, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { HeroArt } from "@/components/landing/HeroArt";
import { LandingForm } from "@/components/landing/LandingForm";
import { Providers } from "@/components/layout/Providers";
import { takeQuestion } from "@/lib/pendingQuestion";
import { useScene } from "@/scene/sceneStore";
import en from "@messages/en.json";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));

function show(children: React.ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      <Providers dir="ltr" theme="light" motion="reduced" textLanguage="en">
        {children}
      </Providers>
    </NextIntlClientProvider>,
  );
}

beforeEach(() => {
  useScene.setState({ ready: false, failed: false, state: "hero", slots: [] });
  sessionStorage.clear();
  push.mockClear();
});

describe("question box of the start page", () => {
  const field = () => screen.getByRole("textbox", { name: en.landing.questionLabel });
  const ask = () => fireEvent.click(screen.getByRole("button", { name: en.landing.ask }));

  it("asks for a question before it goes anywhere", () => {
    show(<LandingForm signedIn={false} />);
    ask();
    expect(screen.getByRole("alert")).toHaveTextContent(en.landing.emptyQuestion);
    expect(push).not.toHaveBeenCalled();
  });

  it("keeps the question of a visitor and leads to signing in", () => {
    show(<LandingForm signedIn={false} />);
    fireEvent.change(field(), { target: { value: " Hadith about patience " } });
    ask();
    expect(push).toHaveBeenCalledWith("/login?next=%2Fchat");
    expect(takeQuestion()).toBe("Hadith about patience");
  });

  it("puts an example into the box without sending it", () => {
    show(<LandingForm signedIn />);
    fireEvent.click(screen.getByRole("button", { name: en.chat.exampleTwo }));
    expect(field()).toHaveValue(en.chat.exampleTwo);
    expect(field()).toHaveFocus();
    expect(push).not.toHaveBeenCalled();
    ask();
    expect(push).toHaveBeenCalledWith("/chat");
  });
});

describe("tiled star", () => {
  it("is drawn at once and offers its place to the 3D one", () => {
    const view = show(<HeroArt />);
    expect(view.container.querySelector("[data-hero=drawn] svg")).not.toBeNull();
    expect(useScene.getState().slots).toMatchObject([{ id: "hero", state: "hero", loads: true }]);
    view.unmount();
    expect(useScene.getState().slots).toEqual([]);
  });

  it("hands over only while the canvas is ready", () => {
    const view = show(<HeroArt loads={false} />);
    act(() => useScene.getState().setReady(true));
    expect(view.container.querySelector("[data-hero='3d']")).not.toBeNull();
    act(() => useScene.getState().fail());
    expect(view.container.querySelector("[data-hero=drawn]")).not.toBeNull();
  });
});
