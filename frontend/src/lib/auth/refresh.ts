import "server-only";

import { createHash } from "node:crypto";
import * as z from "zod";

import { backendFetch } from "@/lib/api/backend";

/** Requests that arrive this soon after a refresh get the same new tokens. */
export const REUSE_MS = 10_000;

const tokenSchema = z.object({ access_token: z.string().min(1), refresh_token: z.string().min(1), expires_in: z.number() });

export interface Tokens {
  access: string;
  refresh: string;
  expiresIn: number;
}

/** `null` means the backend refused the refresh token, so the person has to sign in again. */
type Refreshed = Tokens | null;

/**
 * The backend revokes the whole session when one refresh token is used twice, so two open tabs
 * must never refresh at the same time. This map makes them share one refresh. It lives in the
 * memory of this process: with several server processes it would have to move to a shared store.
 */
const shared = globalThis as typeof globalThis & { __hadithLensRefreshes?: Map<string, Promise<Refreshed>> };
const refreshes = (shared.__hadithLensRefreshes ??= new Map());

const keyOf = (refreshToken: string) => createHash("sha256").update(refreshToken).digest("hex");

export function parseTokens(body: unknown): Tokens | null {
  const parsed = tokenSchema.safeParse(body);
  return parsed.success
    ? { access: parsed.data.access_token, refresh: parsed.data.refresh_token, expiresIn: parsed.data.expires_in }
    : null;
}

export function refreshSession(refreshToken: string, forwardedFor: string | null): Promise<Refreshed> {
  const key = keyOf(refreshToken);
  const running = refreshes.get(key);
  if (running) return running;
  const refresh = requestTokens(refreshToken, forwardedFor);
  refreshes.set(key, refresh);
  const forget = () => {
    if (refreshes.get(key) === refresh) refreshes.delete(key);
  };
  refresh.then(
    () => setTimeout(forget, REUSE_MS).unref(),
    // A failed attempt says nothing about the token, so the next request may try again.
    forget,
  );
  return refresh;
}

async function requestTokens(refreshToken: string, forwardedFor: string | null): Promise<Refreshed> {
  const response = await backendFetch("/auth/refresh", { method: "POST", json: { refresh_token: refreshToken }, forwardedFor });
  if (response.ok) {
    const tokens = parseTokens(await response.json());
    if (tokens) return tokens;
    throw new Error("The backend answered a refresh without tokens");
  }
  await response.body?.cancel();
  if (response.status === 401 || response.status === 422) return null;
  throw new Error(`The backend answered a refresh with ${response.status}`);
}

/** The newest token of a session, when it was refreshed a moment ago in another tab. */
export async function latestRefreshToken(refreshToken: string): Promise<string> {
  const recent = await refreshes.get(keyOf(refreshToken))?.catch(() => null);
  return recent?.refresh ?? refreshToken;
}
