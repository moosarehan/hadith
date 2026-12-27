"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type MouseEvent } from "react";

import { useBook, useOverlays } from "@/components/book/store";
import { Lamp, SiteLanguage } from "@/components/layout/Controls";
import { SignOut } from "@/components/auth/SignOut";
import { useReducedMotion } from "@/components/layout/Preferences";
import { Mark } from "@/components/paper/Mark";

const plainClick = (event: MouseEvent) => event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;

/** A finished page fades away and the book moves before the address changes. */
function useLeave(to: "home" | "shelf", href: string) {
  const router = useRouter();
  const calm = useReducedMotion();
  return (event: MouseEvent) => {
    const { leave, view } = useBook.getState();
    if (!plainClick(event) || !leave || view !== "reading" || calm) return;
    event.preventDefault();
    leave(to);
    setTimeout(() => router.push(href), 420);
  };
}

function Brand() {
  const t = useTranslations();
  return (
    <Link className="brand" id="home0" href="/" prefetch={false} aria-label={t("nav.home")} onClick={useLeave("home", "/")}>
      <Mark done />
      <span>{t("common.appName")}</span>
    </Link>
  );
}

/** Goes back to the empty first page. */
function NewQuestion() {
  const t = useTranslations("book");
  return (
    <Link id="new" href="/chat" onClick={useLeave("home", "/chat")}>
      {t("newQuestion")}
    </Link>
  );
}

function CollectionsLink({ id }: { id?: string }) {
  const t = useTranslations("book");
  return (
    <Link id={id} href="/collections" prefetch={false} onClick={useLeave("shelf", "/collections")}>
      {t("collections")}
    </Link>
  );
}

/** On the pages of the book the explanation opens over them. Elsewhere it has its own page. */
function How() {
  const t = useTranslations("book");
  const pathname = usePathname();
  const over = pathname === "/" || pathname.startsWith("/chat") || pathname.startsWith("/collections") || pathname.startsWith("/hadith");
  return (
    <Link
      id="how"
      href="/about"
      prefetch={false}
      aria-current={pathname === "/about" ? "page" : undefined}
      onClick={(event) => {
        if (!over || !plainClick(event)) return;
        event.preventDefault();
        useOverlays.setState({ how: true });
      }}
    >
      {t("howLink")}
    </Link>
  );
}

const History = () => {
  const t = useTranslations("book");
  return (
    <button type="button" id="mine" aria-haspopup="dialog" onClick={() => useOverlays.setState({ history: true })}>
      {t("yourQuestions")}
    </button>
  );
};

/** Opens and closes a panel, which any press outside it or Escape closes again. */
function usePanel() {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (event.target instanceof Element && (event.target.closest("[role=radiogroup]") || button.current?.contains(event.target))) return;
      setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    addEventListener("click", close);
    addEventListener("keydown", onKey);
    return () => {
      removeEventListener("click", close);
      removeEventListener("keydown", onKey);
    };
  }, [open]);
  return { open, button, toggle: () => setOpen(!open) };
}

export function Header({ signedIn, still = false }: { signedIn: boolean; still?: boolean }) {
  const t = useTranslations("book");
  const pathname = usePathname();
  const view = useBook((store) => store.view);
  const { open, button, toggle } = usePanel();
  const shelf = pathname === "/collections";
  const reading = pathname.startsWith("/hadith/") || (pathname.startsWith("/chat/") && view !== "checking");
  return (
    <header className={still ? "bar" : undefined}>
      <Brand />
      {shelf || reading ? <NewQuestion /> : null}
      <button type="button" id="menu" ref={button} aria-expanded={open} aria-controls="nav" onClick={toggle}>
        {t("menu")}
      </button>
      <div id="nav" className={open ? "ruled on" : undefined}>
        {signedIn ? (
          <History />
        ) : pathname === "/login" || pathname === "/register" ? null : (
          <Link id="mine" href="/login" prefetch={false}>
            {t("signIn")}
          </Link>
        )}
        {shelf ? null : <CollectionsLink id="coll" />}
        <How />
        <SiteLanguage />
        <Lamp />
      </div>
    </header>
  );
}

/** The top line of a conversation with several questions. The rest waits behind "Menu". */
export function ThreadHeader() {
  const t = useTranslations("book");
  const { open, button, toggle } = usePanel();
  return (
    <header className="bar">
      <Brand />
      <NewQuestion />
      <History />
      <CollectionsLink />
      <How />
      <div className="fold">
        <button type="button" ref={button} aria-expanded={open} aria-controls="more-menu" onClick={toggle}>
          {t("menu")}
        </button>
        <div id="more-menu" className="ruled panel" hidden={!open}>
          <SiteLanguage />
          <Lamp />
          <SignOut />
        </div>
      </div>
    </header>
  );
}
