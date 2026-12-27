import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { SiteHeader } from "@/components/layout/SiteHeader";
import { Spread } from "@/components/paper/Spread";

export default async function NotFound() {
  const t = await getTranslations("errors");
  return (
    <>
      <SiteHeader still />
      <Spread>
        <h1>{t("pageNotFoundTitle")}</h1>
        <div className="body">
          <p className="say">{t("pageNotFoundBody")}</p>
          <Link href="/" className="go wide">
            {t("goHome")}
          </Link>
        </div>
      </Spread>
    </>
  );
}
