"use client";

import { Settings2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { SignOutItem } from "@/components/auth/SignOutItem";
import { usePreferences } from "@/components/layout/Preferences";
import { Button, type ButtonProps } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Locale, MotionChoice, Theme } from "@/lib/preferences";

/** Language, theme and movement. Each group is a set of radio items, so the current choice is announced. */
export function SettingsMenuOpen({ variant, signedIn }: { variant: ButtonProps["variant"]; signedIn: boolean }) {
  const t = useTranslations();
  const locale = useLocale();
  const { theme, motion, setTheme, setMotion, setLocale } = usePreferences();
  // It appears because somebody pressed the button, so it starts open.
  const [open, setOpen] = useState(true);
  return (
    <DropdownMenu modal={false} open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant={variant} size="icon" aria-label={t("nav.menu")}>
          <Settings2 aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuRadioGroup value={locale} onValueChange={(value) => setLocale(value as Locale)}>
          <DropdownMenuLabel>{t("settings.language")}</DropdownMenuLabel>
          <DropdownMenuRadioItem value="en" lang="en" dir="ltr">
            {t("settings.english")}
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="ur" lang="ur" dir="rtl">
            {t("settings.urdu")}
          </DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
          <DropdownMenuLabel>{t("settings.theme")}</DropdownMenuLabel>
          <DropdownMenuRadioItem value="light">{t("settings.themeLight")}</DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="night">{t("settings.themeNight")}</DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuRadioGroup value={motion} onValueChange={(value) => setMotion(value as MotionChoice)}>
          <DropdownMenuLabel>{t("settings.motion")}</DropdownMenuLabel>
          <DropdownMenuRadioItem value="full">{t("settings.motionFull")}</DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="reduced">{t("settings.motionReduced")}</DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        {signedIn ? <SignOutItem /> : null}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
