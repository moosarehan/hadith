import { useTranslations } from "next-intl";

import { Square, type Shape } from "@/components/hadith/Square";

const LEVELS = [
  ["sahih_by_collection", "full", "labelByCollection"],
  ["sahih", "full", "sahih"],
  ["hasan", "half", "hasan"],
  ["daif", "none", "daif"],
  ["disputed", null, "labelDisputed"],
  ["mawdu", "no", "mawdu"],
  ["ungraded", "dashed", "ungraded"],
] as const satisfies readonly (readonly [string, Shape | null, string])[];

/** Every authenticity label with its square, and what it means. */
export function LabelTable() {
  const t = useTranslations();
  return (
    <table className="labels">
      <tbody>
        {LEVELS.map(([level, shape, label]) => (
          <tr key={level}>
            <td>{shape ? <Square shape={shape} /> : null}</td>
            <th scope="row">{t(`book.${label}`)}</th>
            <td>{t(`about.${level}`)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
