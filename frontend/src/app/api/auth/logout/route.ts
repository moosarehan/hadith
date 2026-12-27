import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/api/backend";
import { clientAddress, rejectForeign } from "@/lib/api/guard";
import { REFRESH_COOKIE } from "@/lib/auth/cookies";
import { latestRefreshToken } from "@/lib/auth/refresh";
import { clearTokens, withSession } from "@/lib/auth/withSession";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const foreign = rejectForeign(request);
  if (foreign) return foreign;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (refresh) {
    try {
      const forwardedFor = clientAddress(request);
      await withSession(request, forwardedFor, async (token) =>
        backendFetch("/auth/logout", { method: "POST", token, json: { refresh_token: await latestRefreshToken(refresh) }, forwardedFor }),
      );
    } catch {
      // The backend is away. This browser is signed out all the same.
    }
  }
  const result = new NextResponse(null, { status: 204 });
  clearTokens(result.cookies);
  return result;
}
