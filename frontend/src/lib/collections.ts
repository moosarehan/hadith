/**
 * The collections the backend ships with. Used for names when nobody is signed in, because
 * `/collections` needs an account, and to recognise a collection from a citation. The counts are
 * those of the dataset. They also decide how thick a volume is. The backend's own counts replace
 * them on the page as soon as they are known.
 */
export const COLLECTIONS = [
  { id: "bukhari", name: "Sahih al-Bukhari", count: 7583 },
  { id: "muslim", name: "Sahih Muslim", count: 7481 },
  { id: "abudawud", name: "Sunan Abi Dawud", count: 5274 },
  { id: "tirmidhi", name: "Jami at-Tirmidhi", count: 3989 },
  { id: "nasai", name: "Sunan an-Nasai", count: 5683 },
  { id: "ibnmajah", name: "Sunan Ibn Majah", count: 4342 },
] as const;

export type CollectionId = (typeof COLLECTIONS)[number]["id"];

export const isKnownCollection = (id: string): id is CollectionId => COLLECTIONS.some((item) => item.id === id);

const NUMBER = /^\d+(?:\.\d+)?[a-z]?$/;

/** What someone may type as a hadith number. Urdu and Arabic digits are accepted too. */
export function parseHadithNumber(value: string): string | null {
  const number = value
    .replace(/[\u0660-\u0669]/g, (digit) => String(digit.charCodeAt(0) - 0x0660))
    .replace(/[\u06F0-\u06F9]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0))
    .replace(/\s+/g, "")
    .toLowerCase();
  return NUMBER.test(number) ? number : null;
}

/**
 * The page of a hadith, worked out from its citation. Some records in the dataset have no citation
 * number, so they have no page of their own and this returns null.
 */
export function hadithPath(citation: string): string | null {
  const collection = COLLECTIONS.find((item) => citation.startsWith(`${item.name} `));
  if (!collection) return null;
  const number = citation.slice(collection.name.length + 1);
  return NUMBER.test(number) ? `/hadith/${collection.id}/${number}` : null;
}
