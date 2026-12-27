import { useTranslations } from "next-intl";

import { Mark } from "@/components/paper/Mark";

/** What the circle, the dot and the red line mean. Shown in the dialog and on the page about checking. */
export function Marks() {
  const t = useTranslations("book");
  return (
    <>
      <p>{t("how1")}</p>
      <div className="row">
        <Mark />
        <p>{t("how2")}</p>
      </div>
      <div className="row">
        <Mark done />
        <p>{t("how3")}</p>
      </div>
      <div className="row">
        <span className="over" aria-hidden="true" />
        <p>{t("how5")}</p>
      </div>
      <p>{t("how4")}</p>
    </>
  );
}
