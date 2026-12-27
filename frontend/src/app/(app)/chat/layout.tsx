import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { ChatShell } from "@/components/chat/ChatShell";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("meta"))("chat") };
}

export default function ChatLayout({ children }: { children: ReactNode }) {
  return <ChatShell>{children}</ChatShell>;
}
