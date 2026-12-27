import "server-only";

import { NextResponse, type NextRequest } from "next/server";

import { env } from "@/lib/env";

/** Answers in the same form as the backend, so the browser handles one kind of error. */
export function errorResponse(status: number, code: string, message: string): NextResponse {
  return NextResponse.json({ error: { code, message } }, { status, headers: { "Cache-Control": "no-store" } });
}

/**
 * Requests that change something must come from our own pages. Another site cannot fake the Origin
 * header, and it cannot send JSON here without asking first.
 */
export function rejectForeign(request: NextRequest): NextResponse | null {
  if (request.method === "GET") return null;
  const type = request.headers.get("content-type")?.split(";")[0]?.trim().toLowerCase();
  if (request.headers.get("origin") !== env().APP_ORIGIN || type !== "application/json") {
    return errorResponse(403, "forbidden", "This request did not come from this site.");
  }
  return null;
}

/** The backend limits sign-in attempts by address, so it needs to know the visitor's. */
export const clientAddress = (request: NextRequest): string | null => request.headers.get("x-forwarded-for");

const MAX_BODY_BYTES = 64 * 1024;

export class BodyTooLarge extends Error {}

export async function readBody(request: NextRequest): Promise<string> {
  if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) throw new BodyTooLarge();
  const reader = request.body?.getReader();
  if (!reader) return "";
  const decoder = new TextDecoder();
  let text = "";
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return text + decoder.decode();
    size += value.byteLength;
    if (size > MAX_BODY_BYTES) {
      await reader.cancel();
      throw new BodyTooLarge();
    }
    text += decoder.decode(value, { stream: true });
  }
}
