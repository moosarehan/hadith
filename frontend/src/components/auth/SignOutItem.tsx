"use client";

import { LogOut } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu";
import { signOut } from "@/lib/auth/sessionEvents";

export function SignOutItem() {
  const t = useTranslations("nav");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <DropdownMenuSeparator />
      <DropdownMenuItem
        disabled={busy}
        onSelect={(event) => {
          event.preventDefault();
          setBusy(true);
          void signOut().catch(() => setBusy(false));
        }}
      >
        <LogOut aria-hidden className="rtl:-scale-x-100" />
        {busy ? t("signingOut") : t("signOut")}
      </DropdownMenuItem>
    </>
  );
}
