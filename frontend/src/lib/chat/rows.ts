import type { Answer, Hadith } from "@/lib/api/types";

export interface Note {
  /** The place of the statement in the answer. */
  index: number;
  text: string;
  /** The rows of the hadiths it cites. The note stands beside the first one. */
  rows: readonly number[];
}

export interface Row {
  hadith: Hadith;
  notes: readonly Note[];
  cited: boolean;
}

/**
 * Turns an answer into the rows of a page. The hadiths follow the order in which the answer first
 * cites them. One that no statement cites, because its note was not certain enough, keeps its place:
 * it stands before the hadiths that follow it in the backend's order. `loose` are statements without a hadith.
 */
export function rowsOf(answer: Answer): { rows: readonly Row[]; loose: readonly string[] } {
  const ranked = [...new Set(answer.hadiths.map(({ hadith_id }) => hadith_id))];
  const known = new Map(answer.hadiths.map((hadith) => [hadith.hadith_id, hadith]));
  const statements = answer.answer.filter(({ text }) => text.trim() !== "");
  const cited = new Set(statements.flatMap(({ citations }) => citations.filter((id) => known.has(id))));
  const order = [...cited];
  for (const id of ranked.filter((other) => !cited.has(other)).reverse()) {
    const later = new Set(ranked.slice(ranked.indexOf(id) + 1));
    const place = order.findIndex((other) => later.has(other));
    order.splice(place < 0 ? order.length : place, 0, id);
  }
  const notes = statements.map(({ text, citations }, index): Note => ({ index, text, rows: [...new Set(citations.map((id) => order.indexOf(id)).filter((row) => row >= 0))] }));
  const rows = order.flatMap((id, row): Row[] => {
    const hadith = known.get(id);
    return hadith ? [{ hadith, notes: notes.filter(({ rows: own }) => own[0] === row), cited: cited.has(id) }] : [];
  });
  return { rows, loose: notes.filter(({ rows: own }) => own.length === 0).map(({ text }) => text) };
}
