import { redirect } from "next/navigation";

import { HeroArt } from "@/components/landing/HeroArt";
import { AuthForm } from "@/components/auth/AuthForm";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { safeReturnPath } from "@/lib/auth/returnPath";
import { hasSession } from "@/lib/auth/session";

export type AuthSearch = Promise<{ next?: string | string[]; ended?: string | string[] }>;

export async function AuthPage({ mode, searchParams }: { mode: "login" | "register"; searchParams: AuthSearch }) {
  const { next, ended } = await searchParams;
  const target = safeReturnPath(typeof next === "string" ? next : null);
  if (await hasSession()) redirect(target);
  return (
    <>
      <SiteHeader signInLink={false} />
      <main id="content" className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-8 sm:px-6 lg:min-h-[calc(100dvh-var(--header-height))] lg:grid-cols-2">
        <div className="panel mx-auto w-full max-w-md p-6 sm:p-8">
          <AuthForm mode={mode} next={target} ended={ended === "1"} />
        </div>
        <HeroArt loads={false} className="mx-auto w-full max-w-md max-lg:hidden" />
      </main>
    </>
  );
}
