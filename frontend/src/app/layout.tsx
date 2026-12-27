import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Providers } from "@/components/layout/Providers";
import { directionOf, parseHadithLanguage, parseMotion, parseTheme, PREFERENCE_COOKIES } from "@/lib/preferences";
import { SceneHost } from "@/scene/SceneHost";

import { fontVariables } from "./fonts";
import "./globals.css";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return { title: { default: t("landing"), template: `%s · ${t("landing")}` }, description: t("description") };
}

export async function generateViewport(): Promise<Viewport> {
  const theme = parseTheme((await cookies()).get(PREFERENCE_COOKIES.theme)?.value);
  return {
    width: "device-width",
    initialScale: 1,
    // The page gets smaller when the phone keyboard opens, so the question bar stays above it.
    interactiveWidget: "resizes-content",
    themeColor: theme === "night" ? "#0b0f0e" : "#f7f8f7",
  };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [locale, store, t] = await Promise.all([getLocale(), cookies(), getTranslations("common")]);
  const theme = parseTheme(store.get(PREFERENCE_COOKIES.theme)?.value);
  const motion = parseMotion(store.get(PREFERENCE_COOKIES.motion)?.value);
  const textLanguage = parseHadithLanguage(store.get(PREFERENCE_COOKIES.textLanguage)?.value, locale);
  const dir = directionOf(locale);
  return (
    <html lang={locale} dir={dir} data-theme={theme} data-motion={motion} className={fontVariables}>
      <body>
        <a
          href="#content"
          className="fixed start-4 top-2 z-[60] -translate-y-24 rounded-control bg-primary px-4 py-2 text-on-primary focus:translate-y-0"
        >
          {t("skipToContent")}
        </a>
        <NextIntlClientProvider>
          <Providers dir={dir} theme={theme} motion={motion} textLanguage={textLanguage}>
            {children}
            <SceneHost />
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
