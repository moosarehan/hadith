import "server-only";

import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/api/backend";
import { BodyTooLarge, clientAddress, errorResponse, readBody, rejectForeign } from "@/lib/api/guard";
import { errorBodySchema, userSchema } from "@/lib/api/schemas";
import { type Credentials, registerSchema, signInSchema } from "@/lib/auth/credentials";
import { parseTokens } from "@/lib/auth/refresh";
import { storeTokens } from "@/lib/auth/withSession";

/** Passes a backend error on, with its waiting time but without anything else. */
async function passError(response: Response): Promise<NextResponse> {
  const parsed = errorBodySchema.safeParse(await response.json().catch(() => null));
  const { code, message } = parsed.success ? parsed.data.error : { code: "error", message: "The request failed." };
  const result = errorResponse(response.status, code, message);
  const wait = response.headers.get("retry-after");
  if (wait) result.headers.set("Retry-After", wait);
  return result;
}

/** Signs in, and creates the account first when asked. The browser only ever gets the user's data. */
export async function signIn(request: NextRequest, register: boolean): Promise<NextResponse> {
  const foreign = rejectForeign(request);
  if (foreign) return foreign;
  try {
    const body: unknown = JSON.parse(await readBody(request));
    const parsed = (register ? registerSchema : signInSchema).safeParse(body);
    if (!parsed.success) return errorResponse(422, "validation_error", "Check the email and password.");
    return await exchange(parsed.data, register, clientAddress(request));
  } catch (error) {
    if (error instanceof BodyTooLarge) return errorResponse(413, "body_too_large", "This is too long.");
    if (error instanceof SyntaxError) return errorResponse(422, "validation_error", "Check the email and password.");
    console.error(`Sign-in failed: ${error instanceof Error ? error.name : "unknown"}`);
    return errorResponse(502, "unreachable", "The backend could not be reached.");
  }
}

async function exchange({ email, password }: Credentials, register: boolean, forwardedFor: string | null): Promise<NextResponse> {
  if (register) {
    const created = await backendFetch("/auth/register", { method: "POST", json: { email, password }, forwardedFor });
    if (!created.ok) return passError(created);
    await created.body?.cancel();
  }
  const response = await backendFetch("/auth/login", { method: "POST", form: { username: email, password }, forwardedFor });
  // The account exists now, so the person must not be told that registering failed.
  if (!response.ok && register) return errorResponse(409, "created_not_signed_in", "The account was created, but signing in failed.");
  if (!response.ok) return passError(response);
  const tokens = parseTokens(await response.json());
  if (!tokens) throw new Error("The backend answered a sign-in without tokens");
  const me = await backendFetch("/auth/me", { token: tokens.access, forwardedFor });
  const user = userSchema.parse(await me.json());
  const result = NextResponse.json({ user }, { status: register ? 201 : 200, headers: { "Cache-Control": "no-store" } });
  storeTokens(result.cookies, tokens);
  return result;
}
