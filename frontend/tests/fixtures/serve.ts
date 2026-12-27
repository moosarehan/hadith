import { createServer } from "node:http";
import { Readable } from "node:stream";
import { getResponse } from "msw";

import { createBackend } from "./backend.ts";

/** Runs the stand-in backend as a real server, so the whole site can be tested in a browser. */
const port = Number(process.env.MOCK_PORT ?? 8099);
const backend = createBackend({ base: `http://127.0.0.1:${port}/api/v1`, stepMs: Number(process.env.MOCK_STEP_MS ?? 120) });

createServer(async (incoming, outgoing) => {
  const url = `http://127.0.0.1:${port}${incoming.url ?? "/"}`;
  if (incoming.url === "/ready") return void outgoing.end("ok");
  if (incoming.url === "/test/expire") {
    backend.expireAccessTokens();
    return void outgoing.end("ok");
  }
  if (incoming.url === "/test/log") return void outgoing.end(JSON.stringify(backend.log));
  const hasBody = incoming.method !== "GET" && incoming.method !== "HEAD";
  const request = new Request(url, {
    method: incoming.method,
    headers: Object.entries(incoming.headers).map(([name, value]) => [name, String(value)] as [string, string]),
    body: hasBody ? (Readable.toWeb(incoming) as ReadableStream) : undefined,
    duplex: "half",
  } as RequestInit);
  const response = (await getResponse(backend.handlers, request)) ?? new Response("no such address", { status: 404 });
  outgoing.writeHead(response.status, Object.fromEntries(response.headers));
  if (!response.body) return void outgoing.end();
  const reader = response.body.getReader();
  outgoing.on("close", () => void reader.cancel().catch(() => {}));
  for (;;) {
    const { done, value } = await reader.read().catch(() => ({ done: true, value: undefined }));
    if (done) break;
    outgoing.write(value);
  }
  outgoing.end();
}).listen(port, "127.0.0.1", () => process.stdout.write(`stand-in backend on ${port}\n`));
