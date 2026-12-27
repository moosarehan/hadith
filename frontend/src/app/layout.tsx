import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { AppProviders } from "@/components/app/AppProviders";
import { Stage } from "@/components/book/Stage";
import { Overlays } from "@/components/layout/Overlays";
import { Providers } from "@/components/layout/Providers";
import { hasSession } from "@/lib/auth/session";
import { directionOf, parseHadithLanguage, parseMotion, parseTheme, PREFERENCE_COOKIES } from "@/lib/preferences";

import { fontVariables } from "./fonts";
import "./design.css";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return { title: { default: t("landing"), template: `%s · ${t("landing")}` }, description: t("description") };
}

export async function generateViewport(): Promise<Viewport> {
  const theme = parseTheme((await cookies()).get(PREFERENCE_COOKIES.theme)?.value);
  return {
    width: "device-width",
    initialScale: 1,
    // The phone keyboard lies over the page, so the open book keeps its size.
    interactiveWidget: "resizes-visual",
    themeColor: theme === "night" ? "#2c2926" : "#cdccc8",
  };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [locale, store, t, signedIn] = await Promise.all([getLocale(), cookies(), getTranslations("common"), hasSession()]);
  const theme = parseTheme(store.get(PREFERENCE_COOKIES.theme)?.value);
  const motion = parseMotion(store.get(PREFERENCE_COOKIES.motion)?.value);
  const textLanguage = parseHadithLanguage(store.get(PREFERENCE_COOKIES.textLanguage)?.value, locale);
  return (
    <html lang={locale} dir={directionOf(locale)} data-theme={theme} data-motion={motion} className={fontVariables}>
      <body>
        <a href="#content" className="go hop">
          {t("skipToContent")}
        </a>
        <NextIntlClientProvider>
          <Providers theme={theme} motion={motion} textLanguage={textLanguage}>
            <AppProviders>
              {children}
              <Stage signedIn={signedIn} />
              <Overlays signedIn={signedIn} />
            </AppProviders>
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
