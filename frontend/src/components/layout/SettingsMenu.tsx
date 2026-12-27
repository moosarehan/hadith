"use client";

import { Settings2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type ComponentType } from "react";

import { Button, type ButtonProps } from "@/components/ui/button";

type Menu = ComponentType<{ variant: ButtonProps["variant"]; signedIn: boolean }>;
const loadMenu = () => import("@/components/layout/SettingsMenuOpen").then((module) => module.SettingsMenuOpen);

/** The button of the settings menu. The menu itself is downloaded when somebody reaches for it. */
export function SettingsMenu({ variant = "quiet", signedIn = false }: { variant?: ButtonProps["variant"]; signedIn?: boolean }) {
  const t = useTranslations("nav");
  const [Menu, setMenu] = useState<Menu | null>(null);
  if (Menu) return <Menu variant={variant} signedIn={signedIn} />;
  const prepare = () => void loadMenu().catch(() => {});
  return (
    <Button
      variant={variant}
      size="icon"
      aria-label={t("menu")}
      aria-haspopup="menu"
      aria-expanded={false}
      onPointerEnter={prepare}
      onFocus={prepare}
      onClick={() => void loadMenu().then((loaded) => setMenu(() => loaded), () => {})}
    >
      <Settings2 aria-hidden />
    </Button>
  );
}
