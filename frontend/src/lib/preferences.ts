/** Display choices. They are kept in plain cookies so the server can render the right page at once. */
export const LOCALES = ["en", "ur"] as const;
export type Locale = (typeof LOCALES)[number];
export type Theme = "light" | "night";
export type MotionChoice = "full" | "reduced";
/** The language hadith texts are read in. It follows the interface until a reader chooses another one. */
export type HadithLanguage = "ar" | "en" | "ur";

export const PREFERENCE_COOKIES = {
  locale: "hl_locale",
  theme: "hl_theme",
  motion: "hl_motion",
  textLanguage: "hl_text",
} as const;

export const directionOf = (locale: string): "rtl" | "ltr" => (locale === "ur" ? "rtl" : "ltr");

export function parseLocale(value: string | undefined, acceptLanguage?: string | null): Locale {
  if (value === "en" || value === "ur") return value;
  return acceptLanguage?.trim().toLowerCase().startsWith("ur") ? "ur" : "en";
}

export const parseTheme = (value: string | undefined): Theme => (value === "night" ? "night" : "light");
export const parseMotion = (value: string | undefined): MotionChoice => (value === "reduced" ? "reduced" : "full");

export const parseHadithLanguage = (value: string | undefined, locale: Locale): HadithLanguage =>
  value === "ar" || value === "en" || value === "ur" ? value : locale;

export function savePreference(name: keyof typeof PREFERENCE_COOKIES, value: string) {
  document.cookie = `${PREFERENCE_COOKIES[name]}=${value}; Path=/; Max-Age=31536000; SameSite=Lax`;
}
