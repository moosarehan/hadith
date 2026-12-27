import Link from "next/link";
import { getTranslations } from "next-intl/server";

/** Said at the foot of every public page: what this is, and what it is not. */
export async function SiteFooter() {
  const [t, nav] = await Promise.all([getTranslations("about"), getTranslations("nav")]);
  return (
    <footer className="border-t border-rule">
      <div className="mx-auto grid max-w-6xl justify-items-start gap-1 px-4 py-8 text-muted sm:px-6">
        <p>{t("intro")}</p>
        <p>{t("limit1")}</p>
        <Link href="/about" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-link underline underline-offset-4 md:hidden">
          {nav("about")}
        </Link>
      </div>
    </footer>
  );
}
