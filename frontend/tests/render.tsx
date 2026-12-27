import { render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";

import { Providers } from "@/components/layout/Providers";
import type { HadithLanguage, Locale } from "@/lib/preferences";
import en from "@messages/en.json";
import ur from "@messages/ur.json";

export function withApp(
  children: ReactNode,
  { locale = "en", textLanguage = locale }: { locale?: Locale; textLanguage?: HadithLanguage } = {},
) {
  return (
    <NextIntlClientProvider locale={locale} messages={locale === "ur" ? ur : en} timeZone="UTC">
      <Providers dir={locale === "ur" ? "rtl" : "ltr"} theme="light" motion="reduced" textLanguage={textLanguage}>
        {children}
      </Providers>
    </NextIntlClientProvider>
  );
}

export const renderApp = (children: ReactNode, options?: Parameters<typeof withApp>[1]) => render(withApp(children, options));
