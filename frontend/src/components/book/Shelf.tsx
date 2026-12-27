"use client";

import { useRouter } from "next/navigation";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useState, type FormEvent, type RefObject } from "react";

import type { Director } from "@/components/book/director";
import { useBook } from "@/components/book/store";
import { parseHadithNumber, type CollectionId } from "@/lib/collections";
import { BOOKS } from "@/scene/papers";

interface Volume {
  id: CollectionId;
  name: string;
  count: number;
}

/** The six collections as volumes on a shelf. The one that is picked up shows its card. */
export function Shelf({ collections, director }: { collections: readonly Volume[]; director: RefObject<Director | null> }) {
  const t = useTranslations("book");
  const { view, picked, card } = useBook();
  const on = view === "shelf";
  const volume = picked === null ? undefined : collections[picked];
  return (
    <section id="shelf" aria-labelledby="shelf-title" inert={!on} className={[on ? "on" : "", picked === null ? "" : "picked"].filter(Boolean).join(" ") || undefined}>
      <div className="top">
        <h2 id="shelf-title" aria-level={on && picked === null ? 1 : undefined}>
          {t("six")}
        </h2>
        <p>{t("shelfNote")}</p>
      </div>
      <div id="vols">
        {collections.map(({ id, name, count }, index) => (
          <button
            key={id}
            type="button"
            className="vol"
            data-collection={id}
            onMouseEnter={() => director.current?.hover(index)}
            onFocus={() => director.current?.hover(index)}
            onMouseLeave={() => director.current?.hover(-1)}
            onBlur={() => director.current?.hover(-1)}
            onClick={() => void director.current?.choose(index)}
          >
            <b>{name}</b>
            <span>{t("countHadiths", { count })}</span>
          </button>
        ))}
      </div>
      {volume && card ? <Card key={volume.id} volume={volume} onBack={() => director.current?.unpick()} /> : null}
    </section>
  );
}

function Card({ volume: { id, name, count }, onBack }: { volume: Volume; onBack: () => void }) {
  const t = useTranslations();
  const format = useFormatter();
  const router = useRouter();
  const locale = useLocale();
  const [invalid, setInvalid] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const number = parseHadithNumber(String(new FormData(event.currentTarget).get("number") ?? ""));
    if (number) router.push(`/hadith/${id}/${number}`);
    else setInvalid(true);
  }

  return (
    <aside id="pick" className="ruled" aria-labelledby="pick-title">
      <h3 id="pick-title" aria-level={1}>
        {name}
      </h3>
      {/* In Urdu the name above is already written in this script. */}
      <p className="ar" lang="ar" dir="rtl" hidden={locale === "ur"}>
        {BOOKS[id].ar.join(" ")}
      </p>
      <dl>
        <dt>{t("book.compiledBy")}</dt>
        <dd>{t(`compilers.${id}.name`)}</dd>
        <dt>{t("book.died")}</dt>
        <dd>{t(`compilers.${id}.died`)}</dd>
        <dt>{t("book.hadithsHere")}</dt>
        <dd>{format.number(count)}</dd>
      </dl>
      <form id="go" autoComplete="off" onSubmit={submit} noValidate>
        <label htmlFor="number">{t("book.goToNumber")}</label>
        <div className={invalid ? "write bad" : "write"}>
          <input
            id="number"
            name="number"
            inputMode="numeric"
            maxLength={10}
            placeholder="1"
            aria-invalid={invalid || undefined}
            aria-describedby={invalid ? "number-error" : undefined}
            onInput={() => setInvalid(false)}
          />
          <button type="submit" className="go">
            {t("book.open")}
          </button>
        </div>
        {invalid ? (
          <p id="number-error" role="alert" className="err">
            {t("collections.numberInvalid")}
          </p>
        ) : null}
      </form>
      <button type="button" className="link" onClick={onBack}>
        {t("book.backToAll")}
      </button>
    </aside>
  );
}
