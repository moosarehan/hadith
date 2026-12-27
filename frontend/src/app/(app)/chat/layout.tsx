import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("chat") };
}

export default function ChatLayout({ children }: { children: ReactNode }) {
  return children;
}
