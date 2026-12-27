"use client";

import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  const t = useTranslations();
  return (
    <main id="content" className="mx-auto grid max-w-3xl justify-items-start gap-4 px-4 py-12 sm:px-6">
      <h1 className="headline text-3xl">{t("errors.generic")}</h1>
      <Button onClick={reset}>{t("common.tryAgain")}</Button>
    </main>
  );
}
