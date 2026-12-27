"use client";

import type { ReactNode } from "react";

import { PreferencesProvider } from "@/components/layout/Preferences";
import type { HadithLanguage, MotionChoice, Theme } from "@/lib/preferences";

export function Providers({
  theme,
  motion,
  textLanguage,
  children,
}: {
  theme: Theme;
  motion: MotionChoice;
  textLanguage: HadithLanguage;
  children: ReactNode;
}) {
  return (
    <PreferencesProvider initialTheme={theme} initialMotion={motion} initialTextLanguage={textLanguage}>
      {children}
    </PreferencesProvider>
  );
}
