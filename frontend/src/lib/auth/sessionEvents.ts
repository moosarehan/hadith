import { dropQuestion } from "@/lib/pendingQuestion";

/**
 * "ended": the backend no longer accepts the session. "signedOut": the person signed out, here or
 * in another tab. Whoever holds private data listens and throws it away.
 */
export type SessionEvent = "ended" | "signedOut";
type Listener = (event: SessionEvent) => void;

const listeners = new Set<Listener>();
const CHANNEL = "hl_session";

export const reportSession = (event: SessionEvent) => listeners.forEach((listener) => listener(event));

export function onSessionEvent(listener: Listener): () => void {
  listeners.add(listener);
  const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel(CHANNEL) : null;
  if (channel) channel.onmessage = () => listener("signedOut");
  return () => {
    listeners.delete(listener);
    channel?.close();
  };
}

export async function signOut(): Promise<void> {
  try {
    await fetch("/api/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  } finally {
    dropQuestion();
    reportSession("signedOut");
    if (typeof BroadcastChannel === "function") {
      const channel = new BroadcastChannel(CHANNEL);
      channel.postMessage("signedOut");
      channel.close();
    }
  }
  // A full page load also empties everything the router has kept, so the router is not used here.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/");
}
