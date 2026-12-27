import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { Shelf } from "@/components/collections/Shelf";
import { Authenticity } from "@/components/hadith/Authenticity";
import { HeroArt } from "@/components/landing/HeroArt";
import { LandingForm } from "@/components/landing/LandingForm";
import { Steps } from "@/components/landing/Steps";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Button } from "@/components/ui/button";
import { hasSession } from "@/lib/auth/session";
import { collectionNames } from "@/lib/collectionNames";
import { COLLECTIONS } from "@/lib/collections";

const STEPS = [
  ["step1Title", "step1"],
  ["step2Title", "step2"],
  ["step3Title", "step3"],
  ["step4Title", "step4"],
] as const;
const LEVELS = ["sahih_by_collection", "sahih", "hasan", "disputed", "daif", "mawdu", "ungraded"] as const;

export default async function LandingPage() {
  const [t, about, collections, nav, signedIn, books] = await Promise.all([
    getTranslations("landing"),
    getTranslations("about"),
    getTranslations("collections"),
    getTranslations("nav"),
    hasSession(),
    collectionNames(),
  ]);
  return (
    <>
      <SiteHeader />
      <main id="content">
        <section className="relative overflow-hidden">
          <div aria-hidden className="tiled absolute inset-0" />
          <div className="relative mx-auto grid max-w-6xl items-center gap-x-12 gap-y-6 px-4 py-6 sm:px-6 lg:min-h-[min(44rem,calc(100dvh-var(--header-height)))] lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] lg:py-12">
            <HeroArt className="mx-auto w-44 sm:w-72 lg:order-2 lg:w-full" />
            <div className="grid gap-6">
              <h1 className="headline text-[2rem] whitespace-pre-line sm:text-5xl lg:text-[3.4rem] lang-ur:sm:text-4xl lang-ur:lg:text-[2.6rem]">{t("headline")}</h1>
              <LandingForm signedIn={signedIn} />
              <p className="max-w-(--measure) text-muted">{t("scope", { books })}</p>
            </div>
          </div>
        </section>

        <section aria-labelledby="steps-title" className="border-t border-rule bg-surface">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 sm:py-20">
            <h2 id="steps-title" className="headline text-3xl sm:text-4xl">{about("stepsTitle")}</h2>
            <Steps steps={STEPS.map(([title, text]) => ({ title: about(title), text: about(text, { books }) }))} />
          </div>
        </section>

        <section aria-labelledby="books-title" className="border-t border-rule">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 sm:py-20">
            <div className="grid gap-2">
              <h2 id="books-title" className="headline text-3xl sm:text-4xl">{collections("title")}</h2>
              <p className="text-muted">{collections("intro")}</p>
            </div>
            <Shelf collections={COLLECTIONS} href={signedIn ? "/collections" : "/login?next=%2Fcollections"} />
          </div>
        </section>

        <section aria-labelledby="grades-title" className="border-t border-rule bg-surface">
          <div className="mx-auto grid max-w-6xl gap-8 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-2 lg:gap-16">
            <div className="grid content-start justify-items-start gap-4">
              <h2 id="grades-title" className="headline text-3xl sm:text-4xl">{about("gradesTitle")}</h2>
              <p className="reading text-muted">{about("gradesIntro")}</p>
              <Button asChild variant="outline">
                <Link href="/about">{nav("about")}</Link>
              </Button>
            </div>
            <ul className="grid content-start gap-3">
              {LEVELS.map((level) => (
                <li key={level}>
                  <Authenticity as="span" hadith={{ authenticity: level, authenticity_label: level }} />
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
