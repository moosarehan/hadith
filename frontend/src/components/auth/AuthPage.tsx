import { redirect } from "next/navigation";

import { AuthForm } from "@/components/auth/AuthForm";
import { SavedQuestion } from "@/components/auth/SavedQuestion";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { Spread } from "@/components/paper/Spread";
import { safeReturnPath } from "@/lib/auth/returnPath";
import { hasSession } from "@/lib/auth/session";

export type AuthSearch = Promise<{ next?: string | string[]; ended?: string | string[] }>;

export async function AuthPage({ mode, searchParams }: { mode: "login" | "register"; searchParams: AuthSearch }) {
  const { next, ended } = await searchParams;
  const target = safeReturnPath(typeof next === "string" ? next : null);
  if (await hasSession()) redirect(target);
  return (
    <>
      <SiteHeader still />
      <Spread label={<SavedQuestion />}>
        <AuthForm mode={mode} next={target} ended={ended === "1"} />
      </Spread>
    </>
  );
}
