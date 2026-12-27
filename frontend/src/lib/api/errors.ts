import { ApiError } from "@/lib/api/client";

/** The names of the messages in messages/*.json, under "errors". */
export type ErrorText =
  | "generic" | "network" | "dropped" | "busy" | "rateLimited" | "rateLimitedNoTime" | "quota" | "unavailable" | "invalid" | "notFound";

const BY_CODE: Record<string, ErrorText> = {
  network: "network",
  unreachable: "network",
  dropped: "dropped",
  conversation_busy: "busy",
  provider_quota: "quota",
  provider_unavailable: "unavailable",
  validation_error: "invalid",
  body_too_large: "invalid",
  not_found: "notFound",
};

export function errorText(error: unknown): ErrorText {
  if (!(error instanceof ApiError)) return "generic";
  if (error.code === "rate_limited") return error.retryAfter ? "rateLimited" : "rateLimitedNoTime";
  const known = Object.hasOwn(BY_CODE, error.code) ? BY_CODE[error.code] : undefined;
  if (known) return known;
  if (error.status === 429) return error.retryAfter ? "rateLimited" : "rateLimitedNoTime";
  return error.status === 503 ? "unavailable" : "generic";
}

export const isSignedOut = (error: unknown) => error instanceof ApiError && error.status === 401;
