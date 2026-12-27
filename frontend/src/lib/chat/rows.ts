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
 * cites them. Those that no statement cites come last. `loose` are statements without a hadith.
 */
export function rowsOf(answer: Answer): { rows: readonly Row[]; loose: readonly string[] } {
  const known = new Map(answer.hadiths.map((hadith) => [hadith.hadith_id, hadith]));
  const statements = answer.answer.filter(({ text }) => text.trim() !== "");
  const order = [...new Set(statements.flatMap(({ citations }) => citations.filter((id) => known.has(id))))];
  const notes = statements.map(({ text, citations }, index): Note => ({ index, text, rows: [...new Set(citations.map((id) => order.indexOf(id)).filter((row) => row >= 0))] }));
  const cited = order.flatMap((id, row): Row[] => {
    const hadith = known.get(id);
    return hadith ? [{ hadith, notes: notes.filter(({ rows }) => rows[0] === row), cited: true }] : [];
  });
  const rest = answer.hadiths.filter(({ hadith_id }) => !order.includes(hadith_id)).map((hadith): Row => ({ hadith, notes: [], cited: false }));
  return { rows: [...cited, ...rest], loose: notes.filter(({ rows }) => rows.length === 0).map(({ text }) => text) };
}
