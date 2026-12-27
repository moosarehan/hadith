"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/chat", key: "ask" },
  { href: "/collections", key: "collections" },
  { href: "/about", key: "about" },
] as const;

export function MainNav({ signedIn, className }: { signedIn: boolean; className?: string }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  return (
    <nav
      aria-label={t("main")}
      // Signed out there is one link, which a phone gets at the foot of the page instead of in its own row.
      className={cn("max-md:order-last max-md:w-full", !signedIn && "max-md:hidden", className)}
    >
      {/* One row on every screen. On a very narrow one it slides sideways. */}
      <ul className="-m-1 flex gap-1 overflow-x-auto p-1">
        {LINKS.filter((link) => signedIn || link.href === "/about").map(({ href, key }) => (
          <li key={href} className="shrink-0">
            <Link
              href={href}
              prefetch={false}
              aria-current={pathname.startsWith(href) ? "page" : undefined}
              className="inline-flex min-h-11 items-center whitespace-nowrap rounded-control px-2 font-medium sm:px-3 text-muted transition-colors hover:bg-sunk hover:text-text aria-[current=page]:bg-highlight aria-[current=page]:text-text"
            >
              {t(key)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
