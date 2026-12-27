import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { HadithPage } from "@/components/hadith/HadithPage";
import { parseHadithNumber } from "@/lib/collections";

type Params = Promise<{ collection: string; citation: string }>;

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("hadith") };
}

export default async function Page({ params }: { params: Params }) {
  const { collection, citation } = await params;
  const number = parseHadithNumber(decodeURIComponent(citation));
  if (!number || !/^[a-z]{1,20}$/.test(collection)) notFound();
  return (
    <main id="content" className="mx-auto grid max-w-3xl gap-8 px-4 py-8 sm:px-6 sm:py-12">
      <HadithPage collection={collection} number={number} />
    </main>
  );
}
