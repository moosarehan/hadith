import { create } from "zustand";

/** What the pages of the book show. `reading` is the finished page that lies over the book. */
export type View = "opening" | "home" | "checking" | "reading" | "shelf";

interface BookStore {
  view: View;
  /** `off`: no page has needed the book yet. `flat`: 3D is missing or too slow, the pages lie on the stone. */
  status: "off" | "waiting" | "ready" | "flat";
  /** The volume that was taken from the shelf, and whether its card is shown yet. */
  picked: number | null;
  card: boolean;
  /** The question on the pages, and the conversation it belongs to once that exists. */
  asked: string;
  conversation: string | null;
  /** Moves the book before the address changes, so that a finished page can fade. Only there while the book is. */
  leave: ((to: "home" | "shelf") => void) | null;
}

export const useBook = create<BookStore>(() => ({
  view: "opening",
  status: "off",
  picked: null,
  card: false,
  asked: "",
  conversation: null,
  leave: null,
}));

/** True while the book lies over a page that is already loaded. */
export const useCovered = () => useBook(({ status, view }) => status !== "off" && view !== "reading");

interface Overlays {
  how: boolean;
  history: boolean;
  said: string;
  saying: boolean;
}

/** The parts that lie over every page: the explanation of the marks, the history and the short messages. */
export const useOverlays = create<Overlays>(() => ({ how: false, history: false, said: "", saying: false }));

let timer: ReturnType<typeof setTimeout> | undefined;

/** Shows a short message for a moment, and lets a screen reader say it. */
export function tell(said: string) {
  useOverlays.setState({ said, saying: true });
  clearTimeout(timer);
  timer = setTimeout(() => useOverlays.setState({ saying: false }), 3200);
}
