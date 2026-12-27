"use client";

import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { useOverlays } from "@/components/book/store";
import { HistoryDrawer } from "@/components/chat/HistoryDrawer";
import { Marks } from "@/components/layout/Marks";
import { Panel } from "@/components/layout/Panel";

/** Everything that can lie over any page. */
export function Overlays({ signedIn }: { signedIn: boolean }) {
  const t = useTranslations("book");
  const pathname = usePathname();
  const { how, history, said, saying } = useOverlays();
  const closeHow = () => useOverlays.setState({ how: false });
  useEffect(() => useOverlays.setState({ how: false, history: false }), [pathname]);
  return (
    <>
      <div id="say" role="status" className={saying ? "on" : undefined}>
        {said}
      </div>
      {how ? (
        <Panel id="about" className="ruled" labelledBy="about-title" onClose={closeHow}>
          <h2 id="about-title" tabIndex={-1} autoFocus style={{ outline: 0 }}>
            {t("howTitle")}
          </h2>
          <Marks />
          <button type="button" className="go" onClick={closeHow}>
            {t("close")}
          </button>
        </Panel>
      ) : null}
      {signedIn && history ? <HistoryDrawer onClose={() => useOverlays.setState({ history: false })} /> : null}
    </>
  );
}
