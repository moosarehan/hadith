"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import { useCollectionName } from "@/components/collections/useCollectionName";
import { NumberTicker } from "@/components/imported/number-ticker";
import { PerspectiveBook } from "@/components/imported/perspective-book";
import { Star } from "@/scene/fallback/Star";

const COVERS = ["bg-(--book-1)", "bg-(--book-2)", "bg-(--book-3)", "bg-(--book-4)", "bg-(--book-5)", "bg-(--book-6)"];

interface ShelfItem {
  id: string;
  name: string;
  /** Not known to somebody who is not signed in. */
  count?: number;
}

/** The collections as books on a shelf. A book is a link when `href` is given, otherwise a button. */
export function Shelf({ collections, href, onChoose }: { collections: readonly ShelfItem[]; href?: string; onChoose?: (id: string) => void }) {
  const t = useTranslations("collections");
  const nameOf = useCollectionName();
  return (
    <ul className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-3 lg:grid-cols-6">
      {collections.map((collection, index) => {
        const name = nameOf(collection);
        const { count } = collection;
        const book = (
          <>
            <span className="block border-b-[6px] border-rule-strong px-3 pb-px">
              <PerspectiveBook className={COVERS[index % COVERS.length]}>
                <span className="absolute inset-[9%] rounded-sm border border-white/35" />
                <Star className="w-[46%] [--star-centre:#ffffff] [--star-piece:rgb(255_255_255/0.82)] [--star-recess:transparent]" />
              </PerspectiveBook>
            </span>
            <span className="mt-3 block text-lg leading-snug font-semibold group-hover:text-link lang-ur:leading-loose">{name}</span>{" "}
            {count === undefined ? null : (
              <span className="block text-muted">
                {/* The name of the button is made from its content, so what is read never counts up. */}
                <NumberTicker value={count} format={(value) => t("count", { count: value })} spoken={`${t("count", { count })}. ${t("choose", { name })}`} />
              </span>
            )}
          </>
        );
        return (
          <li key={collection.id}>
            {href ? (
              <Link href={href} prefetch={false} className="group block">
                {book}
              </Link>
            ) : (
              <button type="button" onClick={() => onChoose?.(collection.id)} className="group block w-full text-start">
                {book}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
