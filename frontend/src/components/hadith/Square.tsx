/** Filled: sahih. Half filled: hasan. Empty: weak. Crossed: fabricated. Dashed: no grade. */
export type Shape = "full" | "half" | "none" | "no" | "dashed";

/** The square beside the words of a grade. It never stands without them. */
export const Square = ({ shape }: { shape: Shape }) => <i className={`g ${shape}`} aria-hidden="true" />;
