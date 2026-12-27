"use client";

import { useRouter } from "next/navigation";
import { createContext, use, useCallback, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

import { savePreference, type HadithLanguage, type Locale, type MotionChoice, type Theme } from "@/lib/preferences";

interface Preferences {
  theme: Theme;
  motion: MotionChoice;
  textLanguage: HadithLanguage;
  setTheme: (theme: Theme) => void;
  setMotion: (motion: MotionChoice) => void;
  setLocale: (locale: Locale) => void;
  setTextLanguage: (language: HadithLanguage) => void;
}

const PreferencesContext = createContext<Preferences | null>(null);

export function PreferencesProvider({
  initialTheme,
  initialMotion,
  initialTextLanguage,
  children,
}: {
  initialTheme: Theme;
  initialMotion: MotionChoice;
  initialTextLanguage: HadithLanguage;
  children: ReactNode;
}) {
  const router = useRouter();
  const [theme, setThemeState] = useState(initialTheme);
  const [motion, setMotionState] = useState(initialMotion);
  const [textLanguage, setTextLanguageState] = useState(initialTextLanguage);

  const setTheme = useCallback((next: Theme) => {
    savePreference("theme", next);
    document.documentElement.dataset.theme = next;
    setThemeState(next);
  }, []);
  const setMotion = useCallback((next: MotionChoice) => {
    savePreference("motion", next);
    document.documentElement.dataset.motion = next;
    setMotionState(next);
  }, []);
  const setTextLanguage = useCallback((next: HadithLanguage) => {
    savePreference("textLanguage", next);
    setTextLanguageState(next);
  }, []);
  const setLocale = useCallback(
    (next: Locale) => {
      savePreference("locale", next);
      // The translation changes with the interface. On the page of a hadith it can still be chosen by itself.
      setTextLanguage(next);
      router.refresh();
    },
    [router, setTextLanguage],
  );

  const value = useMemo(
    () => ({ theme, motion, textLanguage, setTheme, setMotion, setLocale, setTextLanguage }),
    [theme, motion, textLanguage, setTheme, setMotion, setLocale, setTextLanguage],
  );
  return <PreferencesContext value={value}>{children}</PreferencesContext>;
}

export function usePreferences(): Preferences {
  const value = use(PreferencesContext);
  if (!value) throw new Error("usePreferences needs PreferencesProvider");
  return value;
}

/** Follows a media query. The server cannot know the answer, so it uses `onServer`. */
export function useMediaQuery(query: string, onServer = false): boolean {
  return useSyncExternalStore(
    useCallback(
      (notify) => {
        const list = window.matchMedia(query);
        list.addEventListener("change", notify);
        return () => list.removeEventListener("change", notify);
      },
      [query],
    ),
    () => window.matchMedia(query).matches,
    () => onServer,
  );
}

/** True when the device asks for less movement or the person switched movement off here. */
export function useReducedMotion(): boolean {
  const device = useMediaQuery("(prefers-reduced-motion: reduce)");
  return usePreferences().motion === "reduced" || device;
}
