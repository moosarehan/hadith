import type { CollectionId } from "@/lib/collections";
import { hash, type CombName, type PaperName, type Recipe } from "@/scene/marble";

interface BookFacts extends Recipe {
  /** The title on the volume, in its two lines. */
  ar: readonly [string, string];
}

/** Every collection keeps its own marbled paper. The values belong to the design. */
export const BOOKS: Record<CollectionId, BookFacts> = {
  bukhari: { paper: "moss", comb: "nest", seed: 21, ar: ["صحيح", "البخاري"] },
  muslim: { paper: "madder", comb: "nonpareil", seed: 3, ar: ["صحيح", "مسلم"] },
  abudawud: { paper: "bone", comb: "shawl", seed: 8, ar: ["سنن", "أبي داود"] },
  tirmidhi: { paper: "ochre", comb: "tide", seed: 9, ar: ["جامع", "الترمذي"] },
  nasai: { paper: "rose", comb: "nonpareil", seed: 41, ar: ["سنن", "النسائي"] },
  ibnmajah: { paper: "soot", comb: "shawl", seed: 7, ar: ["سنن", "ابن ماجه"] },
};

const PAPER: readonly PaperName[] = ["moss", "madder", "rose", "bone", "soot", "ochre"];
const COMB: readonly CombName[] = ["shawl", "nest", "nonpareil", "bouquet", "tide"];

/** The same question always gets the same paper. */
export function paperFor(question: string): Recipe {
  const h = hash(question.trim().toLowerCase());
  return { seed: h % 99991, paper: PAPER[h % 6] ?? "moss", comb: COMB[(h >>> 9) % 5] ?? "shawl" };
}
