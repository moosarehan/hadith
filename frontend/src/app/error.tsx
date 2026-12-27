"use client";

import { useTranslations } from "next-intl";

import { Spread } from "@/components/paper/Spread";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  const t = useTranslations();
  return (
    <Spread>
      <h1>{t("errors.generic")}</h1>
      <div className="body">
        <button type="button" className="go wide" onClick={reset}>
          {t("common.tryAgain")}
        </button>
      </div>
    </Spread>
  );
}
