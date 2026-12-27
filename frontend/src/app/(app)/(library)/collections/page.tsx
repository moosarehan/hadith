import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { SiteHeader } from "@/components/layout/SiteHeader";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("collections") };
}

/** The shelf is part of the book. See components/book/Stage.tsx. */
export default function CollectionsPage() {
  return <SiteHeader />;
}
