"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useCollectionName } from "@/components/collections/useCollectionName";
import { Apparatus, HadithBody } from "@/components/hadith/Hadith";
import { useTranslationLanguage } from "@/components/hadith/useHadithWords";
import { LanguageChoice } from "@/components/layout/Controls";
import { usePreferences } from "@/components/layout/Preferences";
import { Marble } from "@/components/paper/Marble";
import { api, ApiError, keys } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { COLLECTIONS, isKnownCollection } from "@/lib/collections";
import { BOOKS, paperFor } from "@/scene/papers";

/** The complete record of one hadith number, with every narration that carries the number. */
export function HadithPage({ collection, number }: { collection: string; number: string }) {
  const t = useTranslations();
  const nameOf = useCollectionName();
  const language = useTranslationLanguage();
  const { setTextLanguage } = usePreferences();
  const query = useQuery({ queryKey: keys.hadith(collection, number), queryFn: ({ signal }) => api.hadith(collection, number, signal), staleTime: Infinity });
  const name = nameOf(COLLECTIONS.find((item) => item.id === collection) ?? { id: collection, name: collection });
  const missing = query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422);
  const [current, setCurrent] = useState(0);

  // The number that is being read is marked in the margin.
  const count = query.data?.length ?? 0;
  useEffect(() => {
    if (count < 2) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) if (entry.isIntersecting) setCurrent(Number(entry.target.closest<HTMLElement>("[data-row]")?.dataset.row));
      },
      { rootMargin: "-20% 0px -70% 0px" },
    );
    document.querySelectorAll("#one .had").forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, [count]);

  if (query.isPending || query.isError) {
    return (
      <div className="leafgrid">
        <div className="under bare">
          {query.isPending ? (
            <p className="aside">{t("common.loading")}</p>
          ) : (
            <>
              <h1 className="title">{missing ? t("hadith.notFoundTitle") : t("hadith.failed")}</h1>
              <p role="alert" className="say">
                {missing
                  ? t("hadith.notFoundBody", { collection: name, number })
                  : t(`errors.${errorText(query.error)}`, { seconds: query.error instanceof ApiError ? (query.error.retryAfter ?? 0) : 0 })}
              </p>
              <p>
                {missing ? (
                  <Link href="/collections" className="go">
                    {t("book.collections")}
                  </Link>
                ) : (
                  <button type="button" className="go" onClick={() => void query.refetch()}>
                    {t("common.tryAgain")}
                  </button>
                )}
              </p>
            </>
          )}
        </div>
      </div>
    );
  }

  const several = query.data.length > 1;
  const chapter = query.data[0]?.chapter;
  return (
    <article className="leafgrid" id="one" style={{ "--n": query.data.length } as React.CSSProperties}>
      <div className="frame" />
      <div className="head">
        <Marble recipe={isKnownCollection(collection) ? BOOKS[collection] : paperFor(collection)} w={1400} h={700} zoom={0.62} />
        <div className="label ruled">
          <h1>
            {name} <bdi>{number}</bdi>
          </h1>
          <p>{several ? t("book.share", { count }) : <bdi>{chapter}</bdi>}</p>
        </div>
      </div>
      {several ? (
        <nav className="note" aria-label={t("book.withNumber")}>
          {query.data.map((hadith, row) => (
            <a key={hadith.hadith_id} className="link" href={`#narration-${row}`} aria-current={row === current ? "true" : undefined} onClick={() => setCurrent(row)}>
              <bdi>{hadith.citation.split(" ").at(-1)}</bdi>
            </a>
          ))}
        </nav>
      ) : null}
      {query.data.map((hadith, row) => (
        <div key={hadith.hadith_id} className={row === query.data.length - 1 ? "item last" : "item"} data-row={row} style={{ "--i": row } as React.CSSProperties}>
          <HadithBody
            id={`narration-${row}`}
            heading="h2"
            hadith={hadith}
            mark="empty"
            link={false}
            tools={<LanguageChoice label={t("book.translation")} value={language} onChange={setTextLanguage} />}
          />
          <Apparatus hadith={hadith} mark="empty" last={row === query.data.length - 1} />
        </div>
      ))}
    </article>
  );
}
