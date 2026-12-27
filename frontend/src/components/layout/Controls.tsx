"use client";

import { useLocale, useTranslations } from "next-intl";
import type { KeyboardEvent, ReactNode } from "react";

import { usePreferences } from "@/components/layout/Preferences";

/** Two languages side by side. The dark strip slides to the one that is on. */
export function LanguageChoice({ label, value, onChange, id }: { label: string; value: "en" | "ur"; onChange: (value: "en" | "ur") => void; id?: string }) {
  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (!event.key.startsWith("Arrow")) return;
    event.preventDefault();
    onChange(value === "ur" ? "en" : "ur");
    const other = event.currentTarget.nextElementSibling ?? event.currentTarget.previousElementSibling;
    if (other instanceof HTMLButtonElement) other.focus();
    else (event.currentTarget.previousElementSibling as HTMLElement | null)?.focus();
  }
  const option = (lang: "en" | "ur", name: ReactNode) => (
    <button type="button" role="radio" lang={lang} aria-checked={value === lang} tabIndex={value === lang ? 0 : -1} onClick={() => value !== lang && onChange(lang)} onKeyDown={onKeyDown}>
      {name}
    </button>
  );
  return (
    <div className={value === "ur" ? "seg ur" : "seg"} id={id} dir="ltr" role="radiogroup" aria-label={label}>
      {option("en", "English")}
      {option("ur", "اردو")}
      <i aria-hidden="true" />
    </div>
  );
}

export function SiteLanguage() {
  const t = useTranslations("settings");
  const locale = useLocale();
  const { setLocale } = usePreferences();
  return <LanguageChoice id="lang" label={t("language")} value={locale === "ur" ? "ur" : "en"} onChange={setLocale} />;
}

export function Lamp() {
  const t = useTranslations("book");
  const { theme, setTheme } = usePreferences();
  const night = theme === "night";
  return (
    <button type="button" id="lamp" aria-pressed={night} onClick={() => setTheme(night ? "light" : "night")}>
      {t(night ? "day" : "night")}
    </button>
  );
}
