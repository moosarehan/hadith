/** Status 0 means that no answer arrived at all. */
export class ApiError extends Error {
  readonly raisedAt = Date.now();

  constructor(
    readonly status: number,
    readonly code: string,
    /** Seconds to wait, when the backend says so. */
    readonly retryAfter: number | null = null,
  ) {
    super(code);
    this.name = "ApiError";
  }
}

type Checks = typeof import("@/lib/api/checks");

/**
 * The checks weigh 32 KB, and no page needs them to appear. They are loaded right after the page, and
 * always before a request is sent: no answer is used unchecked.
 */
export async function loadChecks(): Promise<Checks> {
  try {
    return await import("@/lib/api/checks");
  } catch {
    throw new ApiError(0, "network");
  }
}

export async function errorFrom(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const parsed = (await loadChecks()).errorBodySchema.safeParse(body);
  const wait = Number.parseInt(response.headers.get("retry-after") ?? "", 10);
  return new ApiError(response.status, parsed.success ? parsed.data.error.code : "error", Number.isFinite(wait) ? wait : null);
}

/** The browser only ever talks to this site. The session travels in cookies it cannot read. */
export async function send(path: string, init: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<Response> {
  const method = init.method ?? "GET";
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: method === "GET" ? undefined : { "Content-Type": "application/json" },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, "network");
  }
  if (!response.ok) throw await errorFrom(response);
  return response;
}

async function json<Result>(choose: (checks: Checks) => { parse: (value: unknown) => Result }, ...request: Parameters<typeof send>): Promise<Result> {
  const schema = choose(await loadChecks());
  const response = await send(...request);
  return schema.parse(await response.json());
}

const PAGE_SIZE = 30;

export const api = {
  signIn: (body: { email: string; password: string }) => json((checks) => checks.sessionSchema, "/auth/login", { method: "POST", body }),
  register: (body: { email: string; password: string }) => json((checks) => checks.sessionSchema, "/auth/register", { method: "POST", body }),
  signOut: () => send("/auth/logout", { method: "POST", body: {} }),
  me: (signal?: AbortSignal) => json((checks) => checks.sessionSchema, "/auth/me", { signal }),
  conversations: (offset: number, signal?: AbortSignal) =>
    json((checks) => checks.conversationPageSchema, `/conversations?limit=${PAGE_SIZE}&offset=${offset}`, { signal }),
  conversation: (id: string, signal?: AbortSignal) => json((checks) => checks.conversationDetailSchema, `/conversations/${encodeURIComponent(id)}`, { signal }),
  createConversation: (title: string | undefined) =>
    json((checks) => checks.conversationSchema, "/conversations", { method: "POST", body: title ? { title } : {} }),
  renameConversation: (id: string, title: string) =>
    json((checks) => checks.conversationSchema, `/conversations/${encodeURIComponent(id)}`, { method: "PATCH", body: { title } }),
  deleteConversation: (id: string) => send(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  collections: (signal?: AbortSignal) => json((checks) => checks.collectionsSchema, "/collections", { signal }),
  hadith: (collection: string, number: string, signal?: AbortSignal) =>
    json((checks) => checks.hadithsSchema, `/hadiths/${encodeURIComponent(collection)}/${encodeURIComponent(number)}`, { signal }),
  ask: (conversationId: string, message: string, signal: AbortSignal) =>
    send(`/conversations/${encodeURIComponent(conversationId)}/messages/stream`, { method: "POST", body: { message }, signal }),
};

export const keys = {
  me: ["me"] as const,
  conversations: ["conversations"] as const,
  conversation: (id: string) => ["conversation", id] as const,
  collections: ["collections"] as const,
  hadith: (collection: string, number: string) => ["hadith", collection, number] as const,
};
