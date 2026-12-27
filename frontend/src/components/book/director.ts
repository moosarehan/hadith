import { pin } from "@/components/book/fit";
import { lift, soak } from "@/components/book/ink";
import { useBook, type View } from "@/components/book/store";
import { sixVolumes } from "@/components/book/title";
import { combTime } from "@/components/paper/Marble";
import { sheet } from "@/scene/marble";
import { paperFor } from "@/scene/papers";
import type { Book, PageLayout, Quads } from "@/scene/book";

type Library = typeof import("@/scene/book");
type Page = "left" | "right" | "plate";
type Destination = "home" | "shelf" | "page";

interface Options {
  night: boolean;
  /** Movement is off. Everything is there at once. */
  calm: boolean;
  urdu: boolean;
}

/** Switches for the tests that compare this site with the prototype. They are not in a normal build. */
export const TESTING = process.env.NEXT_PUBLIC_TEST_HOOKS === "1";
const switches = (): { HOLD?: unknown; FINE?: boolean; STEP?: number } => (TESTING ? (window as { HOLD?: unknown; FINE?: boolean; STEP?: number }) : {});

/** How long the book may take to get ready before the pages are shown flat. */
const PATIENCE = 2500;
const PAGES: readonly Page[] = ["left", "right", "plate"];
/** A lining of 3.8 by 4.7 on a page that is 10 high. The same numbers as PLATE in the scene. */
const LABEL = { w: 3.8, h: 4.7 };

const part = (id: string) => document.getElementById(id);
const root = () => document.documentElement;
const opened = {
  get: () => {
    try {
      return sessionStorage.getItem("opened") !== null;
    } catch {
      return false;
    }
  },
  set: () => {
    try {
      sessionStorage.setItem("opened", "1");
    } catch {
      // Without storage the full opening is shown again.
    }
  },
};

export function hasWebGL(): boolean {
  try {
    const context = document.createElement("canvas").getContext("webgl2");
    context?.getExtension("WEBGL_lose_context")?.loseContext();
    return context !== null;
  } catch {
    return false;
  }
}

/** Where the page lies when there is no book: in the middle of the stone. */
function plain(): PageLayout {
  const h = innerHeight - 108;
  // A phone held sideways gets a wide page, as it does in the scene.
  const short = innerHeight < 560;
  const w = short ? Math.min(h * 1.75, innerWidth - 56) : Math.min(h * 0.76, innerWidth - 28);
  return { vw: innerWidth, vh: innerHeight, w, h, left: (innerWidth - w) / 2, top: 72, m: { o: 0.075, g: 0.075, t: 0.058, b: 0.058 }, phone: innerWidth < 640, both: false, side: innerWidth > innerHeight * 1.15, short };
}

export type Director = ReturnType<typeof createDirector>;

/**
 * Leads the book through its views: opening, home, checking, reading and the shelf. The order, the
 * times and the distances are those of design/prototype/index.html. React fills the pages with
 * words. This places them on the paper and shows them when the paper has come to rest.
 */
export function createDirector(options: Options) {
  let { night, calm, urdu } = options;
  let library: Library | null = null;
  let book: Book | null = null;
  let layout: PageLayout | null = null;
  let run = 0;
  let gone = false;
  /** Where the book is going. While it is not ready yet, this is where it will begin. */
  let heading: "open" | Destination = "open";
  let shelved: Promise<void> | null = null;

  const view = () => useBook.getState().view;
  /** After every wait the book may be gone, because the graphics chip can give up at any moment. */
  const current = () => book;
  const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, calm ? Math.min(ms, 500) : ms));
  /** Waits until a movement of the book has come far enough. */
  const reach = (key: "turn" | "dive" | "shelf" | "pick", value: number) =>
    new Promise<void>((resolve) => {
      const look = () => {
        if (!book || calm || gone || book.state[key] >= value) resolve();
        else requestAnimationFrame(look);
      };
      look();
    });

  function show(next: View) {
    useBook.setState({ view: next });
    const { classList } = root();
    classList.toggle("busy", next === "opening" || next === "checking");
    classList.toggle("opening", next === "opening");
  }
  const lay = (page: Page, on: boolean) => part(page)?.classList.toggle("on", on);
  function spread(on: boolean) {
    lay("left", on);
    lay("plate", on);
    if (on) book?.wake(120);
  }

  // ---------- the marbled paper of the question ----------
  const bath = { made: 0, target: 0, width: 760, frame: 0, open: false, done: Promise.resolve() };
  function paint(made: number, width = bath.width) {
    const into = part(layout?.both ? "bath" : "bath1");
    if (into instanceof HTMLCanvasElement) sheet({ ...paperFor(useBook.getState().asked), w: width, h: width / 2, zoom: 0.62, made, into });
  }
  /** Works the paper from its present state to `to`, and says when it is done. */
  function comb(to: number, ms: number): Promise<void> {
    cancelAnimationFrame(bath.frame);
    if (calm) {
      bath.made = to;
      paint(to);
      return Promise.resolve();
    }
    const from = bath.made;
    const start = performance.now();
    return new Promise((resolve) => {
      const step = (now: number) => {
        const k = Math.min(1, Math.max(0, (now - start) / ms));
        const before = performance.now();
        bath.made = from + (to - from) * k;
        paint(bath.made);
        if (performance.now() - before > 34 && bath.width > 380) bath.width = (bath.width * 0.7) & ~1;
        if (k < 1 && !gone) {
          bath.frame = requestAnimationFrame(step);
          return;
        }
        if (to === 1) paint(1, 1200);
        resolve();
      };
      step(start);
    });
  }
  /** Moves the paper on to the stage the backend has reached. Before the page lies there, it waits. */
  function made(target: number) {
    if (target === bath.target) return;
    bath.target = target;
    if (bath.open) bath.done = comb(target, combTime(target));
  }

  // ---------- the pages on the paper ----------
  function place(quads: Quads) {
    for (const key of PAGES) {
      const element = part(key);
      if (element?.classList.contains("on")) pin(element, quads[key]);
    }
    const boxes = quads.box;
    if (!boxes) return;
    const caption = layout?.phone ? 46 : 62;
    part("vols")?.querySelectorAll<HTMLElement>(".vol").forEach((volume, index) => {
      const box = boxes[index];
      if (!box) return;
      const [left, top, right, bottom] = box;
      const width = Math.max(right - left, 120);
      volume.style.width = `${width}px`;
      volume.style.height = `${bottom - top + caption}px`;
      volume.style.transform = `translate(${(left + right - width) / 2}px,${top}px)`;
    });
  }
  function measure(next: PageLayout) {
    layout = next;
    const { m, w, h } = next;
    const unit = h / 10;
    for (const key of PAGES) {
      const element = part(key);
      if (!element) continue;
      const label = key === "plate";
      const width = Math.round(label ? LABEL.w * unit : w * (1 - m.o - m.g));
      element.style.width = `${width}px`;
      element.style.height = `${Math.round(label ? LABEL.h * unit : h * (1 - m.t - m.b))}px`;
      element.style.setProperty("--pw", `${width}px`);
    }
    root().classList.toggle("one", !next.both);
    root().classList.toggle("tray", !next.side);
    const [left, right, plate] = [part("left"), part("right"), part("plate")];
    if (plate) plate.hidden = !next.both;
    if (right) right.hidden = book === null;
    if (!book && left) left.style.transform = `translate(${next.left + w * m.o}px,${next.top + h * m.t}px)`;
  }

  // ---------- the flow ----------
  async function open(seconds: number) {
    const id = ++run;
    heading = "home";
    show("opening");
    spread(false);
    lay("right", false);
    if (book) {
      book.stop(false);
      book.reset();
      book.jump(0);
      const done = book.open(seconds);
      setTimeout(() => {
        if (id !== run) return;
        spread(true);
        const [headline, ink] = [part("headline"), part("ink")];
        if (!calm && headline && ink) soak(headline, ink);
      }, seconds * 1000 * 0.83);
      await done;
    }
    if (id !== run) return;
    spread(true);
    show("home");
    book?.wake(200);
    void shelve();
    opened.set();
  }

  /** Ends the opening at once. */
  function skip() {
    if (view() !== "opening") return;
    if (useBook.getState().status === "waiting") {
      if (heading === "open") heading = "home";
      return;
    }
    run++;
    home();
  }
  function home() {
    heading = "home";
    if (book && library) book.jump(library.INTRO);
    spread(true);
    show("home");
    void shelve();
    opened.set();
  }

  /** The question lifts off the line, the leaf turns, and the paper for the answer is laid out. */
  async function check(question: string) {
    const id = ++run;
    const live = () => id === run;
    heading = "page";
    const input = part("question");
    if (!calm && input instanceof HTMLInputElement && view() === "home") lift(input, question);
    useBook.setState({ asked: question, conversation: null });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    cancelAnimationFrame(bath.frame);
    Object.assign(bath, { made: 0, target: 0, open: false, done: Promise.resolve() });
    paint(0);
    if (input) input.style.opacity = "0";
    await wait(book ? 260 : 0);
    spread(false);
    if (input) input.style.opacity = "";
    await wait(book ? 200 : 0);
    if (!live()) return;
    show("checking");
    if (book) {
      const turned = book.turn();
      await reach("turn", 0.5);
      if (!live()) return;
      lay("left", true);
      current()?.wake(60);
      await turned;
    } else lay("left", true);
    if (!live()) return;
    if (layout?.both && book) {
      lay("right", true);
      book.wake(60);
    }
    bath.open = true;
    if (bath.target > 0) bath.done = comb(bath.target, combTime(bath.target));
  }

  /** The answer is there. A finished paper is seen for a moment before the page opens. */
  async function settle(complete: boolean) {
    const id = run;
    if (complete) {
      while (!bath.open && id === run && !gone) await new Promise((resolve) => setTimeout(resolve, 40));
      await bath.done;
      await wait(950);
    }
    if (id === run && !gone && view() === "checking") await read();
  }

  /** The camera goes into the page, and the finished page takes its place. */
  async function read() {
    const far = view() === "shelf";
    cancelAnimationFrame(bath.frame);
    spread(false);
    lay("right", false);
    const id = ++run;
    if (book && !far) {
      void book.dive(1);
      await reach("dive", 0.43);
    }
    if (id === run) await rest();
  }
  /** Another page lies over the book now. After its fade no more frames are drawn. */
  async function rest() {
    const id = ++run;
    spread(false);
    lay("right", false);
    show("reading");
    await wait(900);
    if (id === run) book?.stop(true);
  }

  async function again() {
    const id = ++run;
    const from = view();
    cancelAnimationFrame(bath.frame);
    lay("right", false);
    if (from === "checking") spread(false);
    book?.stop(false);
    if (book) {
      const { state } = book;
      if (library) book.jump(library.INTRO);
      state.turn = 0;
      if (state.shelf > 0 && from === "reading") state.shelf = state.pick = state.dive = 0;
    }
    unpick(true);
    show("home");
    if (from === "shelf") await book?.shelf(0);
    else if (book && book.state.dive > 0) await book.dive(0);
    if (id !== run) return;
    spread(true);
    // The page has to be usable again before it can take the focus.
    await new Promise((resolve) => setTimeout(resolve));
    if (id === run) part("question")?.focus({ preventScroll: true });
  }

  // ---------- the shelf ----------
  const shelve = () =>
    (shelved ??= (async () => {
      if (!book) return;
      const volumes = await sixVolumes();
      if (gone || !book) return;
      await book.volumes(volumes);
      current()?.flip(urdu);
    })());

  async function toShelf() {
    const id = ++run;
    book?.stop(false);
    if (book) {
      if (library) book.jump(library.INTRO);
      const { state } = book;
      if (view() === "reading") state.dive = state.turn = state.pick = 0;
    }
    unpick(true);
    spread(false);
    lay("right", false);
    await shelve();
    if (id !== run) return;
    show("home");
    const moved = book?.shelf(1);
    await reach("shelf", 0.74);
    if (id !== run) return;
    show("shelf");
    opened.set();
    await moved;
  }

  async function choose(index: number) {
    useBook.setState({ picked: index, card: false });
    const moved = book?.pick(index);
    await reach("pick", 0.5);
    if (useBook.getState().picked !== index) return;
    useBook.setState({ card: true });
    await new Promise((resolve) => setTimeout(resolve));
    if (layout?.side) part("number")?.focus({ preventScroll: true });
    await moved;
  }
  function unpick(now = false) {
    const { picked } = useBook.getState();
    if (picked === null) return;
    useBook.setState({ picked: null, card: false });
    if (now || !book) {
      if (book) book.state.pick = 0;
      if (!now) setTimeout(() => part("vols")?.querySelectorAll<HTMLElement>(".vol")[picked]?.focus({ preventScroll: true }));
      return;
    }
    void book.pick(null).then(() => part("vols")?.querySelectorAll<HTMLElement>(".vol")[picked]?.focus({ preventScroll: true }));
  }

  /** Follows the address. Called twice for the same place, it does nothing the second time. */
  async function go(to: Destination) {
    if (heading === to) return;
    heading = to;
    if (useBook.getState().status === "waiting") {
      // The page itself can be read while the book gets ready behind it.
      if (to === "page") show("reading");
    } else if (to === "home") await again();
    else if (to === "shelf") await toShelf();
    else await rest();
  }

  // ---------- beginning and end ----------
  function flatten() {
    // A book that is still getting ready draws once more, and must not move the pages any longer.
    book?.onframe(() => {});
    book?.dispose();
    book = null;
    root().classList.add("flat");
    useBook.setState({ status: "flat" });
    measure(plain());
  }

  /** Gets the book ready, then opens it or goes straight to the page that was asked for. */
  async function start(to: typeof heading): Promise<void> {
    heading = to;
    const { classList } = root();
    const { HOLD, FINE, STEP } = switches();
    show("opening");
    useBook.setState({ status: "waiting", leave: (place) => void go(place) });
    classList.add("wait");
    const canvas = part("scene");
    const limit = new Promise<never>((_, reject) => setTimeout(reject, HOLD ? 60_000 : PATIENCE, new Error("slow")));
    limit.catch(() => {});
    const began = performance.now();
    try {
      if (!(canvas instanceof HTMLCanvasElement) || !hasWebGL()) throw new Error("no WebGL");
      library = await Promise.race([import("@/scene/book"), limit]);
      if (gone) return;
      book = library.createScene(canvas, { night, still: calm, step: STEP, fine: FINE });
      canvas.addEventListener("webglcontextlost", lost);
      measure(book.layout);
      book.onframe(place);
      // The specks of the paper and the lie of each volume come from one row of chance numbers. The
      // prototype dresses the book here and again with every change of language, so they match only then.
      book.setNight(night);
      await Promise.race([book.ready, limit]);
      if (gone) return;
      // A browser that was busy all the time may only get to the limit afterwards.
      if (!HOLD && performance.now() - began > PATIENCE) throw new Error("slow");
      useBook.setState({ status: "ready" });
    } catch {
      if (gone) return;
      flatten();
    }
    classList.remove("wait");
    classList.add("lit");
    if (HOLD) return;
    if (heading === "page") await rest();
    else if (heading === "shelf") await toShelf();
    else if (heading === "home" || calm || !book) home();
    else await open(opened.get() ? 2.4 : (library?.INTRO ?? 5.2));
  }

  /** The graphics chip gave up. The pages stay where they are, without the book. */
  function lost(event: Event) {
    event.preventDefault();
    if (gone || !book) return;
    flatten();
    if (view() === "opening") {
      run++;
      home();
    }
  }

  let resizing: ReturnType<typeof setTimeout> | undefined;
  function onResize() {
    clearTimeout(resizing);
    resizing = setTimeout(() => layout && measure(book ? book.resize() : plain()), 120);
  }
  addEventListener("resize", onResize);

  function dispose() {
    gone = true;
    run++;
    clearTimeout(resizing);
    cancelAnimationFrame(bath.frame);
    removeEventListener("resize", onResize);
    part("scene")?.removeEventListener("webglcontextlost", lost);
    book?.dispose();
    book = null;
    root().classList.remove("lit", "wait", "flat", "one", "tray", "opening", "busy");
    useBook.setState({ view: "opening", status: "off", picked: null, card: false, leave: null });
  }

  return {
    get book() {
      return book;
    },
    get view() {
      return view();
    },
    start, go, open, skip, check, made, settle, read, rest, again, toShelf, choose, unpick, shelve, dispose,
    hover: (index: number) => book?.hover(index),
    hush: () => book?.hush(),
    replay: () => open(library?.INTRO ?? 5),
    /** The words on the pages changed their length or their direction. */
    set(next: Options) {
      if (next.night !== night || next.urdu !== urdu) book?.setNight(next.night);
      if (next.urdu !== urdu && shelved) book?.flip(next.urdu);
      if (book) book.state.still = next.calm;
      ({ night, calm, urdu } = next);
      book?.wake(150);
    },
  };
}
