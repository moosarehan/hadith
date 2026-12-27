"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { Shelf } from "@/components/collections/Shelf";
import { useCollectionName } from "@/components/collections/useCollectionName";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, keys } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { COLLECTIONS, parseHadithNumber } from "@/lib/collections";

export function Collections() {
  const t = useTranslations();
  const query = useQuery({ queryKey: keys.collections, queryFn: ({ signal }) => api.collections(signal), staleTime: Infinity });
  const [chosen, setChosen] = useState<string>(COLLECTIONS[0].id);
  const number = useRef<HTMLInputElement>(null);
  const collections: readonly { id: string; name: string }[] = query.data ?? COLLECTIONS;

  return (
    <>
      <Lookup collections={collections} chosen={chosen} onChoose={setChosen} numberRef={number} />
      {query.isError ? (
        <div className="grid justify-items-start gap-2">
          <p role="alert" className="text-danger">
            {t("collections.failed")} {t(`errors.${errorText(query.error)}`, { seconds: 0 })}
          </p>
          <Button variant="outline" onClick={() => void query.refetch()}>
            {t("common.tryAgain")}
          </Button>
        </div>
      ) : null}
      {query.isPending ? <p className="text-muted">{t("common.loading")}</p> : null}
      {query.data ? (
        <Shelf
          collections={query.data}
          onChoose={(id) => {
            setChosen(id);
            number.current?.focus();
          }}
        />
      ) : null}
    </>
  );
}

function Lookup({
  collections,
  chosen,
  onChoose,
  numberRef,
}: {
  collections: readonly { id: string; name: string }[];
  chosen: string;
  onChoose: (id: string) => void;
  numberRef: React.RefObject<HTMLInputElement | null>;
}) {
  const t = useTranslations("collections");
  const nameOf = useCollectionName();
  const router = useRouter();
  const [value, setValue] = useState("");
  const [invalid, setInvalid] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    const number = parseHadithNumber(value);
    if (!number) {
      setInvalid(true);
      numberRef.current?.focus();
      return;
    }
    router.push(`/hadith/${chosen}/${number}`);
  }

  return (
    <form onSubmit={submit} noValidate className="panel grid gap-4 p-5 sm:p-6">
      <h2 className="headline text-2xl">{t("lookupTitle")}</h2>
      <div className="grid items-start gap-4 sm:grid-cols-[minmax(0,16rem)_minmax(0,12rem)_auto]">
        <div className="grid gap-1.5">
          <Label htmlFor="collection">{t("collectionLabel")}</Label>
          <select
            id="collection"
            value={chosen}
            onChange={(event) => onChoose(event.target.value)}
            className="min-h-12 w-full min-w-0 rounded-control border border-control bg-surface px-3 text-text focus:border-focus"
          >
            {collections.map((collection) => (
              <option key={collection.id} value={collection.id}>
                {nameOf(collection)}
              </option>
            ))}
          </select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="number">{t("numberLabel")}</Label>
          <Input
            ref={numberRef}
            id="number"
            dir="ltr"
            inputMode="text"
            autoComplete="off"
            className="rtl:text-right"
            value={value}
            aria-invalid={invalid || undefined}
            aria-describedby="number-help"
            onChange={(event) => {
              setValue(event.target.value);
              setInvalid(false);
            }}
          />
        </div>
        <Button type="submit" className="min-h-12 self-end justify-self-start">
          {t("open")}
        </Button>
      </div>
      <p id="number-help" role={invalid ? "alert" : undefined} className={invalid ? "text-danger" : "text-muted"}>
        {invalid ? t("numberInvalid") : t("numberHint")}
      </p>
    </form>
  );
}
