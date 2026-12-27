import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Collections } from "@/components/collections/Collections";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("collections") };
}

export default async function CollectionsPage() {
  const t = await getTranslations("collections");
  return (
    <main id="content" className="mx-auto grid max-w-6xl gap-10 px-4 py-8 sm:px-6 sm:py-12">
      <div className="grid gap-3">
        <h1 className="headline text-4xl">{t("title")}</h1>
        <p className="reading">{t("intro")}</p>
      </div>
      <Collections />
    </main>
  );
}
