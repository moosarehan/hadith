import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { AuthPage, type AuthSearch } from "@/components/auth/AuthPage";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("login") };
}

export default function Page({ searchParams }: { searchParams: AuthSearch }) {
  return <AuthPage mode="login" searchParams={searchParams} />;
}
