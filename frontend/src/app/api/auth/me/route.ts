import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/api/backend";
import { clientAddress, errorResponse } from "@/lib/api/guard";
import { userSchema } from "@/lib/api/schemas";
import { applySession, withSession } from "@/lib/auth/withSession";

export async function GET(request: NextRequest): Promise<NextResponse> {
  try {
    const forwardedFor = clientAddress(request);
    const { response, session } = await withSession(request, forwardedFor, (token) => backendFetch("/auth/me", { token, forwardedFor }));
    const user = userSchema.safeParse(response?.ok ? await response.json() : null);
    const result = user.success
      ? NextResponse.json({ user: user.data }, { headers: { "Cache-Control": "no-store" } })
      : errorResponse(response ? 502 : 401, response ? "unreachable" : "unauthorized", "You are not signed in.");
    applySession(result.cookies, session);
    return result;
  } catch {
    return errorResponse(502, "unreachable", "The backend could not be reached.");
  }
}
