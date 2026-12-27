import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { MainNav } from "@/components/layout/MainNav";
import { SettingsMenu } from "@/components/layout/SettingsMenu";
import { Wordmark } from "@/components/layout/Wordmark";
import { Button } from "@/components/ui/button";
import { hasSession } from "@/lib/auth/session";

export async function SiteHeader({ signInLink = true }: { signInLink?: boolean }) {
  const [t, signedIn] = await Promise.all([getTranslations("nav"), hasSession()]);
  return (
    <header className="sticky top-0 z-20 border-b border-rule bg-page/85 backdrop-blur-md [@media(prefers-reduced-transparency:reduce)]:bg-page">
      <div className="mx-auto flex min-h-(--header-height) max-w-6xl flex-wrap items-center gap-x-2 px-3 py-1 sm:px-6">
        <Wordmark className="me-auto md:me-6" />
        <MainNav signedIn={signedIn} className="md:me-auto" />
        {signedIn || !signInLink ? null : (
          <Button asChild variant="outline">
            <Link href="/login" prefetch={false}>{t("signIn")}</Link>
          </Button>
        )}
        <SettingsMenu signedIn={signedIn} />
      </div>
    </header>
  );
}
