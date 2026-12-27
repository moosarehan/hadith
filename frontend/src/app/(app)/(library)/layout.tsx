import type { ReactNode } from "react";

import { SiteHeader } from "@/components/layout/SiteHeader";

export default function LibraryLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      {children}
    </>
  );
}
