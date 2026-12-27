import { useTranslations } from "next-intl";

import { isKnownCollection } from "@/lib/collections";

/** The name in the reader's language, or the backend's own name for a collection added later. */
export function useCollectionName(): (collection: { id: string; name: string }) => string {
  const t = useTranslations("collections.names");
  return ({ id, name }) => (isKnownCollection(id) ? t(id) : name);
}
