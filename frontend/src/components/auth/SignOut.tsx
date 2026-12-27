"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { signOut } from "@/lib/auth/sessionEvents";

export function SignOut({ className }: { className?: string }) {
  const t = useTranslations("nav");
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      data-sign-out
      className={className}
      disabled={busy}
      onClick={() => {
        setBusy(true);
        void signOut().catch(() => setBusy(false));
      }}
    >
      {t(busy ? "signingOut" : "signOut")}
    </button>
  );
}
