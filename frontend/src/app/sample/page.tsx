import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { HadithCard } from "@/components/hadith/HadithCard";
import { TextLanguageSwitch } from "@/components/hadith/TextLanguageSwitch";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** A page for checking type, colour and direction while developing. It does not exist in production. */
export default async function SamplePage() {
  if (process.env.NODE_ENV === "production") notFound();
  const { HADITHS } = await import("@tests/fixtures/hadiths");
  const t = await getTranslations();
  return (
    <>
      <SiteHeader />
      <main id="content" className="mx-auto grid max-w-6xl gap-10 px-4 py-10 lg:grid-cols-[1fr_26rem]">
        <section className="grid content-start gap-6">
          <h1 className="headline text-4xl whitespace-pre-line sm:text-5xl">{t("landing.headline")}</h1>
          <p className="reading">{t("about.intro")}</p>
          <p className="reading" lang="ar" dir="rtl">
            [نص عربي للاختبار] [FIXTURE ARABIC TEXT]
          </p>
          <p className="reading" lang="hi">
            [नमूना हिंदी पाठ] [FIXTURE HINDI TEXT]
          </p>
          <form className="grid max-w-md gap-3">
            <label htmlFor="sample">{t("landing.questionLabel")}</label>
            <Input id="sample" placeholder={t("landing.placeholder")} />
            <div className="flex flex-wrap gap-2">
              <Button>{t("landing.ask")}</Button>
              <Button variant="outline">{t("common.cancel")}</Button>
              <Button variant="danger">{t("chat.delete")}</Button>
              <Button variant="link">{t("hadith.showAll")}</Button>
            </div>
          </form>
        </section>
        <section className="panel grid content-start gap-8 p-6" aria-label={t("hadith.sources")}>
          <TextLanguageSwitch />
          {Object.values(HADITHS).map((item) => (
            <HadithCard key={item.hadith_id} hadith={item} className="border-t border-rule pt-6 first-of-type:border-t-0" />
          ))}
        </section>
      </main>
    </>
  );
}
