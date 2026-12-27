"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Stages, useStageText } from "@/components/answer/Stages";
import { Failure } from "@/components/answer/Troubles";
import { createDirector, TESTING, type Director } from "@/components/book/director";
import { Ghost, EXAMPLES } from "@/components/book/Ghost";
import { Shelf } from "@/components/book/Shelf";
import { useBook } from "@/components/book/store";
import { useStartConversation } from "@/components/chat/useConversationActions";
import { useCollectionName } from "@/components/collections/useCollectionName";
import { usePreferences, useReducedMotion } from "@/components/layout/Preferences";
import { api, ApiError, keys } from "@/lib/api/client";
import { isSignedOut } from "@/lib/api/errors";
import { cleanQuestion, MAX_QUESTION } from "@/lib/chat/question";
import { progressOf, stop, useStreams } from "@/lib/chat/streams";
import { COLLECTIONS } from "@/lib/collections";
import { detectLanguage, isRightToLeft } from "@/lib/i18n/script";
import { keepQuestion, takeQuestion } from "@/lib/pendingQuestion";

/** Which part of the book an address belongs to. */
function placeOf(pathname: string): "home" | "shelf" | "page" | "away" {
  if (pathname === "/" || pathname === "/chat") return "home";
  if (pathname === "/collections") return "shelf";
  return pathname.startsWith("/chat/") || pathname.startsWith("/hadith/") ? "page" : "away";
}

/**
 * The open book behind the start page, the first question and the shelf. It is one element for all
 * of them, so it stays open while the address changes. It is only made when one of them is visited.
 */
export function Stage({ signedIn }: { signedIn: boolean }) {
  const pathname = usePathname();
  const place = placeOf(pathname);
  const needed = place === "home" || place === "shelf";
  const [made, setMade] = useState(needed);
  if (needed && !made) setMade(true);
  return made ? <OpenBook pathname={pathname} place={place} signedIn={signedIn || pathname !== "/"} /> : null;
}

function OpenBook({ pathname, place, signedIn }: { pathname: string; place: ReturnType<typeof placeOf>; signedIn: boolean }) {
  const t = useTranslations();
  const book = useTranslations("book");
  const format = useFormatter();
  const locale = useLocale();
  const router = useRouter();
  const nameOf = useCollectionName();
  const stageText = useStageText();
  const { theme } = usePreferences();
  const calm = useReducedMotion();
  const { view, status, asked, conversation } = useBook();
  const stream = useStreams((store) => (conversation ? store.streams[conversation] : undefined));
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [urdu, setUrdu] = useState(false);
  const director = useRef<Director | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const example = useRef<string>(EXAMPLES[0]);
  const waiting = useRef<string | null>(null);
  const { mutate } = useStartConversation();

  const options = { night: theme === "night", calm, urdu: locale === "ur" };
  const latest = useRef(options);
  useEffect(() => {
    latest.current = options;
    director.current?.set(options);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the object is new every time, its values are not
  }, [options.night, options.calm, options.urdu]);

  function begin(question: string) {
    setFailure(null);
    void director.current?.check(question);
    mutate(question, {
      onSuccess: ({ id }) => {
        useBook.setState({ conversation: id });
        router.push(`/chat/${id}`);
      },
      onError: (error) => {
        // Without a session the question waits, and is asked after signing in again.
        if (isSignedOut(error)) keepQuestion(question);
        else setFailure(error instanceof ApiError ? error : new ApiError(0, "error"));
      },
    });
  }
  const asker = useRef(begin);
  useEffect(() => {
    asker.current = begin;
  });
  /** Asks the question that waited for signing in, once the empty page is there. */
  const askWaiting = useRef(() => {
    const question = waiting.current;
    if (!question || director.current?.view !== "home") return;
    waiting.current = null;
    asker.current(question);
  });

  // The book is made once and follows the address from then on.
  const first = useRef(true);
  useEffect(() => {
    if (pathname === "/chat") waiting.current ??= takeQuestion();
    const leader = director.current;
    if (!leader || first.current) return;
    // The question that is being checked opens its own page. Any other page replaces it at once.
    if (leader.view === "checking" && place !== "home" && place !== "shelf") {
      if (pathname !== `/chat/${useBook.getState().conversation}`) void leader.rest();
      return;
    }
    void leader.go(place === "away" ? "page" : place).then(() => askWaiting.current());
  }, [pathname, place]);

  const opening = useRef(place);
  useEffect(() => {
    const leader = createDirector(latest.current);
    director.current = leader;
    if (TESTING) {
      const { skip, toShelf, choose } = leader;
      Object.assign(window, { proto: { get book() { return leader.book; }, finish: skip, check: (question: string) => asker.current(question), toShelf, choose } });
    }
    void leader.start(opening.current === "shelf" ? "shelf" : waiting.current ? "home" : "open").then(() => askWaiting.current());
    first.current = false;
    return () => {
      first.current = true;
      director.current = null;
      leader.dispose();
    };
  }, []);

  // Real events comb the paper. When the answer is there, its page opens.
  const progress = progressOf(stream);
  const phase = stream?.phase;
  const answered = stream?.answer?.status === "answered" || stream?.answer?.status === "evidence_only";
  const arrived = conversation !== null && pathname === `/chat/${conversation}`;
  useEffect(() => {
    if (conversation) director.current?.made(progress.made);
  }, [conversation, progress.made]);
  useEffect(() => {
    if (arrived && phase && phase !== "running") void director.current?.settle(phase === "done" && answered);
  }, [arrived, phase, answered]);

  // Any key, tap or scroll ends the opening. On the shelf Escape goes one step back.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const leader = director.current;
      if (!leader || document.querySelector("dialog[open]")) return;
      if (leader.view === "opening" && !["Tab", "Shift"].includes(event.key)) leader.skip();
      else if (leader.view === "shelf" && event.key === "Escape") {
        if (useBook.getState().picked === null) router.push("/chat");
        else leader.unpick();
      }
    };
    const onWheel = () => director.current?.skip();
    addEventListener("keydown", onKey);
    addEventListener("wheel", onWheel, { passive: true });
    return () => {
      removeEventListener("keydown", onKey);
      removeEventListener("wheel", onWheel);
    };
  }, [router]);

  const { data } = useQuery({
    queryKey: keys.collections,
    queryFn: ({ signal }) => api.collections(signal),
    staleTime: Infinity,
    enabled: signedIn && place === "shelf",
  });
  const collections = COLLECTIONS.map(({ id, name, count }) => ({ id, name: nameOf({ id, name }), count: data?.find((item) => item.id === id)?.count ?? count }));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (view !== "home" || !input.current) return;
    // An empty line asks the example that stands in it.
    const question = cleanQuestion(input.current.value) || example.current;
    input.current.value = question;
    setUrdu(isRightToLeft(question));
    if (signedIn) return begin(question);
    keepQuestion(question);
    router.push("/login?next=%2Fchat");
  }

  const checking = view === "checking";
  const covered = view === "reading" || view === "shelf";
  // While a question is being checked, the book lies over its conversation.
  const main = place === "home" || place === "shelf" || checking;
  return (
    <div id="book" className={[place === "away" ? "" : "on", status === "off" ? "first" : ""].filter(Boolean).join(" ") || undefined}>
      <canvas id="scene" aria-hidden="true" onPointerDown={() => director.current?.skip()} />
      <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true">
        <filter id="ink" x="-4%" y="-12%" width="108%" height="124%">
          <feGaussianBlur stdDeviation="0" />
          <feComponentTransfer>
            <feFuncA type="linear" slope="1" intercept="0" />
          </feComponentTransfer>
        </filter>
      </svg>
      <div role={main ? "main" : undefined} id={main ? "content" : undefined} tabIndex={-1}>
        <section className="page" id="left" inert={covered}>
          <div style={{ display: "contents" }} hidden={checking}>
            <h1 id="headline">{book("headline")}</h1>
            <form id="ask" autoComplete="off" onSubmit={submit}>
              <label htmlFor={checking || covered ? undefined : "question"}>{book("label")}</label>
              <div className="write">
                <input
                  ref={input}
                  // The bar below an answer has the same name. Only one of them is there at a time.
                  id={checking || covered ? undefined : "question"}
                  className={urdu ? "u" : undefined}
                  maxLength={MAX_QUESTION}
                  dir="auto"
                  placeholder=" "
                  enterKeyHint="send"
                  aria-describedby="hint"
                  onFocus={() => director.current?.hush()}
                  onInput={(event) => setUrdu(isRightToLeft(event.currentTarget.value))}
                />
                <Ghost shown={example} running={view === "home" && !calm} />
                <button type="submit" className="go">
                  {book("ask")}
                </button>
              </div>
              <p className="hint" id="hint">
                {book("hint")}
              </p>
            </form>
            <div className="small">
              <p>{book("note")}</p>
              <button type="button" className="link" id="tocoll" onClick={() => router.push("/collections")}>
                {book("browse")}
              </button>
            </div>
          </div>
          <div style={{ display: "contents" }} hidden={!checking}>
            {checking ? (
              <h1 className="sr" dir="auto" lang={detectLanguage(asked)}>
                {asked}
              </h1>
            ) : null}
            <canvas className="bath" id="bath1" width="2" height="1" aria-hidden="true" />
            {checking && failure ? (
              <Failure inBook question={asked} error={failure} retryAt={failure.retryAfter ? failure.raisedAt + failure.retryAfter * 1000 : 0} onRetry={() => begin(asked)} />
            ) : (
              <>
                <p id="stage" role="status" data-status={progress.text ?? ""}>
                  {checking ? (progress.text ? stageText(progress.text) : book("reading")) : ""}
                </p>
                <Stages step={progress.step} />
              </>
            )}
          </div>
        </section>
        <section className="page" id="plate" inert={covered || checking}>
          <div className="in">
            <h2>{book("six")}</h2>
            <ul id="counts">
              {collections.map(({ id, name, count }) => (
                <li key={id}>
                  <span>{name}</span>
                  <span>{format.number(count)}</span>
                </li>
              ))}
            </ul>
            <button type="button" className="link" id="browse" onClick={() => router.push("/collections")}>
              {book("browseShort")}
            </button>
          </div>
        </section>
        <section className="page" id="right" aria-hidden="true">
          <div>
            <p>{book("youAsked")}</p>
            <q lang={detectLanguage(asked)} dir="auto">
              {asked}
            </q>
          </div>
          <canvas className="bath" id="bath" width="2" height="1" />
        </section>
        <Shelf collections={collections} director={director} />
      </div>
      <div id="foot" style={{ visibility: view === "home" ? undefined : "hidden" }}>
        {status === "flat" || calm ? null : (
          <button type="button" id="replay" onClick={() => void director.current?.replay()}>
            {book("replay")}
          </button>
        )}
      </div>
      <button type="button" id="skip" hidden={!(view === "opening" || (checking && conversation !== null && phase === "running"))} onClick={() => (checking && conversation ? stop(conversation) : director.current?.skip())}>
        {checking ? t("chat.stop") : book("skip")}
      </button>
    </div>
  );
}
