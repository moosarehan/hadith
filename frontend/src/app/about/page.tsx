import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { LabelTable } from "@/components/hadith/LabelTable";
import { Marks } from "@/components/layout/Marks";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Marble } from "@/components/paper/Marble";
import { BOOKS } from "@/scene/papers";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("about") };
}

const LIMITS = ["limit1", "limit2", "limit3", "limit4", "limit5"] as const;

export default async function AboutPage() {
  const [t, book] = await Promise.all([getTranslations("about"), getTranslations("book")]);
  return (
    <div className="sheet">
      <SiteHeader still />
      <main id="content" tabIndex={-1} className="thread">
        <article className="leafgrid turn about">
          <div className="frame" />
          <div className="head">
            <Marble recipe={BOOKS.bukhari} w={1400} h={700} zoom={0.62} />
            <div className="label ruled">
              <h1>{book("howLink")}</h1>
              <p>{book("howTitle")}</p>
            </div>
          </div>
          <div className="had">
            <Marks />
            <h2>{t("gradesTitle")}</h2>
            <p>{t("gradesIntro")}</p>
            <LabelTable />
            <h2>{t("limitsTitle")}</h2>
            {LIMITS.map((limit) => (
              <p key={limit}>{t(limit)}</p>
            ))}
          </div>
        </article>
      </main>
    </div>
  );
}
