import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";
import { NextRequest } from "next/server";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { DELETE, GET, POST } from "@/app/api/[...path]/route";
import { POST as login } from "@/app/api/auth/login/route";
import { POST as logout } from "@/app/api/auth/logout/route";
import { GET as me } from "@/app/api/auth/me/route";
import { POST as register } from "@/app/api/auth/register/route";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/auth/cookies";
import { createBackend, type FakeBackend } from "@tests/fixtures/backend";

const ORIGIN = "http://localhost:5173";
const BACKEND = "http://backend.test/api/v1";
vi.stubEnv("API_BASE_URL", BACKEND);
vi.stubEnv("APP_ORIGIN", ORIGIN);

const server = setupServer();
let backend: FakeBackend;
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => {
  backend = createBackend({ base: BACKEND, stepMs: 5 });
  server.use(...backend.handlers);
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

type Jar = Map<string, string>;

function request(path: string, { jar, headers, ...init }: { method?: string; body?: unknown; jar?: Jar; headers?: Record<string, string>; signal?: AbortSignal } = {}) {
  const cookie = [...(jar ?? [])].map(([name, value]) => `${name}=${value}`).join("; ");
  return new NextRequest(`${ORIGIN}${path}`, {
    method: init.method ?? "GET",
    signal: init.signal,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    headers: { ...(init.method && init.method !== "GET" ? { origin: ORIGIN, "content-type": "application/json" } : {}), ...(cookie ? { cookie } : {}), ...headers },
  });
}

/** Does what a browser does with Set-Cookie. */
function keep(jar: Jar, response: Response) {
  for (const line of response.headers.getSetCookie()) {
    const [pair = "", ...attributes] = line.split("; ");
    const [name = "", value = ""] = [pair.slice(0, pair.indexOf("=")), pair.slice(pair.indexOf("=") + 1)];
    if (attributes.includes("Max-Age=0")) jar.delete(name);
    else jar.set(name, value);
  }
}

const call = (handler: typeof GET, path: string, init?: Parameters<typeof request>[1]) =>
  handler(request(`/api/${path}`, init), { params: Promise.resolve({ path: path.split("?")[0]?.split("/") ?? [] }) });

const person = { email: "reader@example.com", password: "test-only-password" };
async function signedIn(): Promise<Jar> {
  const jar: Jar = new Map();
  keep(jar, await register(request("/api/auth/register", { method: "POST", body: person })));
  return jar;
}

describe("signing in", () => {
  it("keeps the tokens in HttpOnly cookies and gives the browser only the user", async () => {
    const response = await register(request("/api/auth/register", { method: "POST", body: person, headers: { "x-forwarded-for": "203.0.113.7" } }));
    expect(response.status).toBe(201);
    const text = await response.text();
    expect(Object.keys(JSON.parse(text))).toEqual(["user"]);
    expect(text).not.toMatch(/access-|refresh-|token/);
    const cookies = response.headers.getSetCookie();
    expect(cookies).toHaveLength(2);
    for (const cookie of cookies) {
      expect(cookie).toMatch(/HttpOnly/i);
      expect(cookie).toMatch(/SameSite=lax/i);
      expect(cookie).toContain("Path=/");
    }
    expect(backend.log.forwardedFor).toEqual(["203.0.113.7", "203.0.113.7"]);
  });

  it("passes on why it failed, without cookies", async () => {
    const wrong = await login(request("/api/auth/login", { method: "POST", body: person }));
    expect([wrong.status, wrong.headers.getSetCookie()]).toEqual([401, []]);
    const limited = await login(request("/api/auth/login", { method: "POST", body: { ...person, email: "limited@example.com" } }));
    expect([limited.status, limited.headers.get("retry-after")]).toEqual([429, "7"]);
    await signedIn();
    const taken = await register(request("/api/auth/register", { method: "POST", body: person }));
    expect([taken.status, (await taken.json()).error.code]).toEqual([409, "email_taken"]);
  });
});

describe("requests from elsewhere", () => {
  it.each([
    ["another origin", { origin: "https://evil.example" }], ["a similar origin", { origin: `${ORIGIN}.evil.example` }], ["the origin null", { origin: "null" }],
    ["a form", { "content-type": "application/x-www-form-urlencoded" }], ["plain text", { "content-type": "text/plain" }],
  ])("refuses %s with 403", async (_, headers) => {
    const jar = await signedIn();
    for (const [handler, path] of [[login, "auth/login"], [register, "auth/register"], [logout, "auth/logout"]] as const) {
      expect((await handler(request(`/api/${path}`, { method: "POST", body: person, jar, headers }))).status).toBe(403);
    }
    expect((await call(POST, "conversations", { method: "POST", body: {}, jar, headers })).status).toBe(403);
    expect((await call(DELETE, `conversations/${crypto.randomUUID()}`, { method: "DELETE", jar, headers })).status).toBe(403);
  });

  it("refuses a request without an origin", async () => {
    const foreign = new NextRequest(`${ORIGIN}/api/conversations`, { method: "POST", body: "{}", headers: { "content-type": "application/json" } });
    expect((await POST(foreign, { params: Promise.resolve({ path: ["conversations"] }) })).status).toBe(403);
  });

  it("never forwards a path that is not listed", async () => {
    const reached = vi.fn();
    server.use(http.all(`${BACKEND}/health/ready`, () => (reached(), HttpResponse.json({}))));
    const jar = await signedIn();
    expect((await call(GET, "health/ready", { jar })).status).toBe(404);
    expect(reached).not.toHaveBeenCalled();
  });
});

describe("keeping the session", () => {
  it("refreshes once and tries again when the access token has expired", async () => {
    const jar = await signedIn();
    const before = jar.get(REFRESH_COOKIE);
    backend.expireAccessTokens();
    const response = await call(GET, "conversations", { jar });
    keep(jar, response);
    expect(response.status).toBe(200);
    expect(backend.log).toMatchObject({ refreshes: 1, refreshFailures: 0 });
    expect(jar.get(REFRESH_COOKIE)).not.toBe(before);
  });

  it("refreshes first when the access cookie is gone", async () => {
    const jar = await signedIn();
    jar.delete(ACCESS_COOKIE);
    expect((await me(request("/api/auth/me", { jar }))).status).toBe(200);
    expect(backend.log.refreshes).toBe(1);
  });

  it("makes exactly one refresh for two tabs that expire together, and both stay signed in", async () => {
    const jar = await signedIn();
    backend.expireAccessTokens();
    const [first, second] = [new Map(jar), new Map(jar)];
    const answers = await Promise.all([call(GET, "conversations", { jar: first }), me(request("/api/auth/me", { jar: second }))]);
    expect(answers.map((answer) => answer.status)).toEqual([200, 200]);
    expect(backend.log).toMatchObject({ refreshes: 1, refreshFailures: 0 });
    keep(first, answers[0]);
    keep(second, answers[1]);
    expect(first).toEqual(second);
    // A tab that is a little late still sends the old cookies. It gets the same tokens.
    expect((await call(GET, "conversations", { jar: new Map([[REFRESH_COOKIE, jar.get(REFRESH_COOKIE) ?? ""]]) })).status).toBe(200);
    expect(backend.log).toMatchObject({ refreshes: 1, refreshFailures: 0 });
    for (const tab of [first, second]) expect((await me(request("/api/auth/me", { jar: tab }))).status).toBe(200);
  });

  it("clears the cookies when the session is really over", async () => {
    const jar: Jar = new Map([[ACCESS_COOKIE, "old"], [REFRESH_COOKIE, "unknown"]]);
    const response = await call(GET, "conversations", { jar });
    keep(jar, response);
    expect(response.status).toBe(401);
    expect(jar.size).toBe(0);
  });

  it("keeps the cookies when the backend is only away", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const jar = await signedIn();
    server.use(http.get(`${BACKEND}/conversations`, () => HttpResponse.error()));
    const response = await call(GET, "conversations", { jar });
    expect([response.status, response.headers.getSetCookie()]).toEqual([502, []]);
  });

  it("gives the browser the new tokens even when the request after the refresh fails", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const jar = await signedIn();
    jar.delete(ACCESS_COOKIE);
    const old = jar.get(REFRESH_COOKIE);
    server.use(http.get(`${BACKEND}/conversations`, () => HttpResponse.error(), { once: true }));
    const response = await call(GET, "conversations", { jar });
    keep(jar, response);
    expect(response.status).toBe(502);
    expect(jar.get(REFRESH_COOKIE)).not.toBe(old);
    expect((await call(GET, "conversations", { jar })).status).toBe(200);
    expect(backend.log).toMatchObject({ refreshes: 1, refreshFailures: 0 });
  });

  it("signs out with the newest token and clears the cookies", async () => {
    const jar = await signedIn();
    const old = new Map(jar);
    backend.expireAccessTokens();
    keep(jar, await call(GET, "conversations", { jar }));
    const response = await logout(request("/api/auth/logout", { method: "POST", body: {}, jar: old }));
    keep(old, response);
    expect([response.status, old.size]).toEqual([204, 0]);
    // Both the old and the rotated token are useless now.
    const late = await call(GET, "conversations", { jar: new Map([[REFRESH_COOKIE, jar.get(REFRESH_COOKIE) ?? ""]]) });
    expect(late.status).toBe(401);
  });
});

describe("streaming", () => {
  const start = async (question: string, signal?: AbortSignal) => {
    const jar = await signedIn();
    const { id } = await (await call(POST, "conversations", { method: "POST", body: { title: "t" }, jar })).json();
    return call(POST, `conversations/${id}/messages/stream`, { method: "POST", body: { message: question }, jar, signal });
  };

  it("passes events on as they arrive", async () => {
    const response = await start("patience");
    expect(response.headers.get("content-type")).toContain("text/event-stream");
    expect(response.headers.get("cache-control")).toBe("no-store");
    const reader = response.body?.getReader();
    const first = new TextDecoder().decode((await reader?.read())?.value);
    expect(first).toContain("understanding");
    expect(first).not.toContain("event: done");
    await reader?.cancel();
  });

  it("stops the backend when the browser goes away", async () => {
    const browser = new AbortController();
    const response = await start("slow patience", browser.signal);
    await response.body?.getReader().read();
    browser.abort();
    await vi.waitFor(() => expect(backend.log.cancelled).toBe(1));
  });

  it("refuses a body that is too large", async () => {
    expect((await start("a".repeat(70_000))).status).toBe(413);
  });

  it("writes no question, password or token to the log", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    server.use(http.post(`${BACKEND}/conversations/:id/messages/stream`, () => HttpResponse.error()));
    expect((await start("a very private question")).status).toBe(502);
    expect(log).toHaveBeenCalled();
    expect(JSON.stringify(log.mock.calls)).not.toMatch(/private|test-only-password|access-|refresh-/);
  });
});
