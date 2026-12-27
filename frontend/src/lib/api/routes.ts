/**
 * Everything the browser may reach on the backend. A request that is not in this list is refused,
 * so this server can never be used as an open door to the backend.
 */
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

interface AllowedRoute {
  method: "GET" | "POST" | "PATCH" | "DELETE";
  path: RegExp;
  query?: Record<string, RegExp>;
  stream?: boolean;
}

const PAGING = { limit: /^\d{1,3}$/, offset: /^\d{1,7}$/ };

const ROUTES: readonly AllowedRoute[] = [
  { method: "GET", path: /^conversations$/, query: PAGING },
  { method: "POST", path: /^conversations$/ },
  { method: "GET", path: new RegExp(`^conversations/${UUID}$`) },
  { method: "PATCH", path: new RegExp(`^conversations/${UUID}$`) },
  { method: "DELETE", path: new RegExp(`^conversations/${UUID}$`) },
  { method: "POST", path: new RegExp(`^conversations/${UUID}/messages/stream$`), stream: true },
  { method: "GET", path: /^collections$/ },
  { method: "GET", path: /^hadiths\/[a-z]{1,20}\/\d{1,6}(?:\.\d{1,2})?[a-z]?$/ },
];

/** Returns the backend path for an allowed request, or null. */
export function allowedPath(method: string, segments: readonly string[], query: URLSearchParams): { path: string; stream: boolean } | null {
  const path = segments.join("/");
  const route = ROUTES.find((candidate) => candidate.method === method && candidate.path.test(path));
  if (!route) return null;
  const search = new URLSearchParams();
  for (const [name, pattern] of Object.entries(route.query ?? {})) {
    const value = query.get(name);
    if (value !== null && pattern.test(value)) search.set(name, value);
  }
  return { path: `/${path}${search.size > 0 ? `?${search}` : ""}`, stream: route.stream ?? false };
}
