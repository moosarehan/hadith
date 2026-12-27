import "server-only";

import { env } from "@/lib/env";

export interface BackendRequest {
  method?: string;
  token?: string;
  json?: unknown;
  /** Text that is already JSON and is passed on unchanged. */
  body?: string;
  form?: Record<string, string>;
  forwardedFor?: string | null;
  signal?: AbortSignal;
  accept?: string;
}

/** Every request from this server to the FastAPI backend goes through here. */
export function backendFetch(path: string, request: BackendRequest = {}): Promise<Response> {
  const headers = new Headers({ Accept: request.accept ?? "application/json" });
  let body: BodyInit | undefined;
  if (request.form) {
    body = new URLSearchParams(request.form);
  } else if (request.json !== undefined || request.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = request.body ?? JSON.stringify(request.json);
  }
  if (request.token) headers.set("Authorization", `Bearer ${request.token}`);
  if (request.forwardedFor) headers.set("X-Forwarded-For", request.forwardedFor);
  return fetch(`${env().API_BASE_URL}${path}`, {
    method: request.method ?? "GET",
    headers,
    body,
    cache: "no-store",
    redirect: "manual",
    signal: request.signal,
  });
}
