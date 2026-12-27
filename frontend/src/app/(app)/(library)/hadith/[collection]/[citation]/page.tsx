import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { Reading } from "@/components/book/Reading";
import { HadithPage } from "@/components/hadith/HadithPage";
import { SiteHeader } from "@/components/layout/SiteHeader";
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
    <Reading>
      <SiteHeader />
      <div id="read" tabIndex={-1}>
        <main id="content" tabIndex={-1}>
          <HadithPage collection={collection} number={number} />
        </main>
      </div>
    </Reading>
  );
}
