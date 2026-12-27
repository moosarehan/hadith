import "server-only";

import { getFormatter, getTranslations } from "next-intl/server";
import { cookies } from "next/headers";

import { ACCESS_COOKIE } from "@/lib/auth/cookies";
import { backendFetch } from "@/lib/api/backend";
import { collectionsSchema } from "@/lib/api/schemas";
import { COLLECTIONS, isKnownCollection } from "@/lib/collections";

/** The enabled collections as one phrase. Signed-out visitors get the names this site ships with. */
export async function collectionNames(): Promise<string> {
  const [t, format, enabled] = await Promise.all([getTranslations("collections.names"), getFormatter(), enabledCollections()]);
  return format.list(enabled.map(({ id, name }) => (isKnownCollection(id) ? t(id) : name)));
}

async function enabledCollections(): Promise<readonly { id: string; name: string }[]> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return COLLECTIONS;
  try {
    // The names are not worth a slow page, so this gives up quickly.
    const response = await backendFetch("/collections", { token, signal: AbortSignal.timeout(700) });
    const parsed = collectionsSchema.safeParse(response.ok ? await response.json() : null);
    return parsed.success && parsed.data.length > 0 ? parsed.data : COLLECTIONS;
  } catch {
    return COLLECTIONS;
  }
}
