import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { SiteHeader } from "@/components/layout/SiteHeader";
import { Button } from "@/components/ui/button";

export default async function NotFound() {
  const t = await getTranslations("errors");
  return (
    <>
      <SiteHeader />
      <main id="content" className="mx-auto grid max-w-3xl justify-items-start gap-4 px-4 py-12 sm:px-6">
        <h1 className="headline text-4xl">{t("pageNotFoundTitle")}</h1>
        <p className="reading">{t("pageNotFoundBody")}</p>
        <Button asChild>
          <Link href="/">{t("goHome")}</Link>
        </Button>
      </main>
    </>
  );
}
