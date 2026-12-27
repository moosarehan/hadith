"use client";

import { Direction } from "radix-ui";
import type { ReactNode } from "react";

import { PreferencesProvider } from "@/components/layout/Preferences";
import type { HadithLanguage, MotionChoice, Theme } from "@/lib/preferences";

export function Providers({
  dir,
  theme,
  motion,
  textLanguage,
  children,
}: {
  dir: "rtl" | "ltr";
  theme: Theme;
  motion: MotionChoice;
  textLanguage: HadithLanguage;
  children: ReactNode;
}) {
  return (
    <Direction.Provider dir={dir}>
      <PreferencesProvider initialTheme={theme} initialMotion={motion} initialTextLanguage={textLanguage}>
        {children}
      </PreferencesProvider>
    </Direction.Provider>
  );
}
