"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useCollectionName } from "@/components/collections/useCollectionName";
import { HadithCard } from "@/components/hadith/HadithCard";
import { TextLanguageSwitch } from "@/components/hadith/TextLanguageSwitch";
import { Button } from "@/components/ui/button";
import { api, ApiError, keys } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { COLLECTIONS } from "@/lib/collections";

/** The complete record of one hadith number, with every narration that carries the number. */
export function HadithPage({ collection, number }: { collection: string; number: string }) {
  const t = useTranslations();
  const nameOf = useCollectionName();
  const query = useQuery({ queryKey: keys.hadith(collection, number), queryFn: ({ signal }) => api.hadith(collection, number, signal), staleTime: Infinity });
  const name = nameOf(COLLECTIONS.find((item) => item.id === collection) ?? { id: collection, name: collection });
  const missing = query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422);

  if (query.isPending) return <p className="text-muted">{t("common.loading")}</p>;
  if (query.isError) {
    return (
      <div className="grid justify-items-start gap-4">
        <h1 className="headline text-3xl">{missing ? t("hadith.notFoundTitle") : t("hadith.failed")}</h1>
        <p role="alert">
          {missing ? t("hadith.notFoundBody", { collection: name, number }) : t(`errors.${errorText(query.error)}`, { seconds: query.error instanceof ApiError ? (query.error.retryAfter ?? 0) : 0 })}
        </p>
        {missing ? (
          <Button asChild>
            <Link href="/collections">{t("nav.collections")}</Link>
          </Button>
        ) : (
          <Button variant="outline" onClick={() => void query.refetch()}>
            {t("common.tryAgain")}
          </Button>
        )}
      </div>
    );
  }

  const [only, ...others] = query.data;
  const several = others.length > 0;
  return (
    <>
      {several ? (
        <div className="grid gap-1">
          <h1 className="headline text-3xl sm:text-4xl">
            {name} <bdi>{number}</bdi>
          </h1>
          <p>
            {t("hadith.variants", { count: query.data.length })} {t("hadith.variantsHelp")}
          </p>
        </div>
      ) : null}
      <TextLanguageSwitch className="sticky top-[calc(var(--header-height)+0.5rem)] z-10 max-w-md" />
      {several
        ? query.data.map((hadith) => <HadithCard key={hadith.hadith_id} hadith={hadith} linkToPage={false} headingLevel="h2" className="panel p-5 sm:p-8" />)
        : only && <HadithCard hadith={only} linkToPage={false} headingLevel="h1" className="panel p-5 sm:p-8" />}
    </>
  );
}
