import "server-only";

import type { NextRequest } from "next/server";

import { errorResponse } from "@/lib/api/guard";
import { ACCESS_COOKIE, cookieOptions, REFRESH_COOKIE, REFRESH_MAX_AGE } from "@/lib/auth/cookies";
import { refreshSession, type Tokens } from "@/lib/auth/refresh";

export type SessionChange = { kind: "none" } | { kind: "renewed"; tokens: Tokens } | { kind: "ended" };

interface CookieWriter {
  set: (name: string, value: string, options: ReturnType<typeof cookieOptions>) => unknown;
}

export function storeTokens(cookies: CookieWriter, tokens: Tokens) {
  cookies.set(ACCESS_COOKIE, tokens.access, cookieOptions(tokens.expiresIn));
  cookies.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(REFRESH_MAX_AGE));
}

export function clearTokens(cookies: CookieWriter) {
  cookies.set(ACCESS_COOKIE, "", cookieOptions(0));
  cookies.set(REFRESH_COOKIE, "", cookieOptions(0));
}

export function applySession(cookies: CookieWriter, change: SessionChange) {
  if (change.kind === "renewed") storeTokens(cookies, change.tokens);
  else if (change.kind === "ended") clearTokens(cookies);
}

/**
 * Runs a backend request with the session of this browser. When the access token is missing or
 * refused, the session is refreshed once and the request is tried once more.
 */
export async function withSession(
  request: NextRequest,
  forwardedFor: string | null,
  send: (accessToken: string) => Promise<Response>,
): Promise<{ response: Response | null; session: SessionChange }> {
  const access = request.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (access) {
    const response = await send(access);
    if (response.status !== 401) return { response, session: { kind: "none" } };
    await response.body?.cancel();
  }
  const tokens = refresh ? await refreshSession(refresh, forwardedFor) : null;
  if (!tokens) return { response: null, session: { kind: "ended" } };
  const session: SessionChange = { kind: "renewed", tokens };
  let response: Response;
  try {
    response = await send(tokens.access);
  } catch (error) {
    // The old refresh token is used up, so the browser must get the new one even now.
    console.error(`Backend request failed after a refresh: ${error instanceof Error ? error.name : "unknown"}`);
    return { response: errorResponse(502, "unreachable", "The backend could not be reached."), session };
  }
  if (response.status !== 401) return { response, session };
  await response.body?.cancel();
  return { response: null, session: { kind: "ended" } };
}
