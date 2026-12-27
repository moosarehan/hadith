import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { Authenticity } from "@/components/hadith/Authenticity";
import { Steps } from "@/components/landing/Steps";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { collectionNames } from "@/lib/collectionNames";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("about") };
}

const STEPS = [
  ["step1Title", "step1"],
  ["step2Title", "step2"],
  ["step3Title", "step3"],
  ["step4Title", "step4"],
] as const;
const LEVELS = ["sahih_by_collection", "sahih", "hasan", "disputed", "daif", "mawdu", "ungraded"] as const;
const LIMITS = ["limit1", "limit2", "limit3", "limit4", "limit5"] as const;

export default async function AboutPage() {
  const [t, books] = await Promise.all([getTranslations("about"), collectionNames()]);
  return (
    <>
      <SiteHeader />
      <main id="content">
        <div className="relative overflow-hidden">
          <div aria-hidden className="tiled absolute inset-0" />
          <div className="relative mx-auto grid max-w-5xl gap-4 px-4 py-12 sm:px-6 sm:py-20">
            <h1 className="headline text-4xl sm:text-5xl">{t("title")}</h1>
            <p className="reading">{t("intro")}</p>
          </div>
        </div>
        <section aria-labelledby="steps-title" className="border-y border-rule bg-surface">
          <div className="mx-auto grid max-w-5xl gap-10 px-4 py-12 sm:px-6 sm:py-16">
            <h2 id="steps-title" className="headline text-3xl">{t("stepsTitle")}</h2>
            <Steps steps={STEPS.map(([title, text]) => ({ title: t(title), text: t(text, { books }) }))} />
          </div>
        </section>
        <section aria-labelledby="grades-title" className="mx-auto grid max-w-5xl gap-6 px-4 py-12 sm:px-6 sm:py-16">
          <div className="grid gap-2">
            <h2 id="grades-title" className="headline text-3xl">{t("gradesTitle")}</h2>
            <p className="reading text-muted">{t("gradesIntro")}</p>
          </div>
          <dl className="panel overflow-hidden">
            {LEVELS.map((level) => (
              <div key={level} className="grid gap-2 border-b border-rule p-5 last:border-b-0 md:grid-cols-[18rem_minmax(0,1fr)] md:gap-6">
                <dt>
                  <Authenticity as="span" hadith={{ authenticity: level, authenticity_label: level }} />
                </dt>
                <dd className="reading">{t(level)}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section aria-labelledby="limits-title" className="mx-auto grid max-w-5xl gap-6 px-4 pb-16 sm:px-6">
          <h2 id="limits-title" className="headline text-3xl">{t("limitsTitle")}</h2>
          <ul className="border-t border-rule">
            {LIMITS.map((limit) => (
              <li key={limit} className="reading max-w-none border-b border-rule py-4">
                {t(limit)}
              </li>
            ))}
          </ul>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
