import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { SiteHeader } from "@/components/layout/SiteHeader";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return { title: { absolute: t("landing") }, description: t("description") };
}

/** The page itself is the open book, which src/components/book/Stage.tsx keeps between addresses. */
export default function StartPage() {
  return <SiteHeader />;
}
