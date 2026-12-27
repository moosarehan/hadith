import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/api/backend";
import { BodyTooLarge, clientAddress, errorResponse, readBody, rejectForeign } from "@/lib/api/guard";
import { allowedPath } from "@/lib/api/routes";
import { applySession, withSession } from "@/lib/auth/withSession";

export const dynamic = "force-dynamic";

/** Only these backend headers reach the browser. */
const PASSED_HEADERS = ["content-type", "retry-after"];

async function handle(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const foreign = rejectForeign(request);
  if (foreign) return foreign;
  const target = allowedPath(request.method, (await params).path, request.nextUrl.searchParams);
  if (!target) return errorResponse(404, "not_found", "This address does not exist.");

  try {
    const hasBody = request.method === "POST" || request.method === "PATCH";
    const body = hasBody ? await readBody(request) : undefined;
    const forwardedFor = clientAddress(request);
    const { response, session } = await withSession(request, forwardedFor, (token) =>
      backendFetch(target.path, {
        method: request.method,
        token,
        body,
        forwardedFor,
        accept: target.stream ? "text/event-stream" : undefined,
        // When the browser goes away or presses Stop, the backend stops working too. A change such
        // as a rename is always finished.
        signal: target.stream || request.method === "GET" ? request.signal : undefined,
      }),
    );
    const result = response ? passOn(response) : errorResponse(401, "unauthorized", "Your session has ended.");
    applySession(result.cookies, session);
    return result;
  } catch (error) {
    if (error instanceof BodyTooLarge) return errorResponse(413, "body_too_large", "This is too long.");
    if (request.signal.aborted) return new Response(null, { status: 499 });
    // The reason only, never the question or a token.
    console.error(`Backend request failed: ${request.method} ${target.path.split("?")[0]}: ${error instanceof Error ? error.name : "unknown"}`);
    return errorResponse(502, "unreachable", "The backend could not be reached.");
  }
}

function passOn(response: Response): NextResponse {
  const headers = new Headers({ "Cache-Control": "no-store", "X-Accel-Buffering": "no" });
  for (const name of PASSED_HEADERS) {
    const value = response.headers.get(name);
    if (value) headers.set(name, value);
  }
  // The body goes through piece by piece, so words appear while the backend writes them.
  return new NextResponse(response.body, { status: response.status, headers });
}

export { handle as DELETE, handle as GET, handle as PATCH, handle as POST };
