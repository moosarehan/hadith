import "server-only";

import { cookies } from "next/headers";

import { REFRESH_COOKIE } from "@/lib/auth/cookies";

/** Only says that a sign-in cookie exists. The backend decides whether it is still valid. */
export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(REFRESH_COOKIE);
}
