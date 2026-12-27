/** The scribes' mark. An empty circle: found. A dot inside: compared with its text. */
export function Mark({ done = false }: { done?: boolean }) {
  return <span className={done ? "mark done" : "mark"} aria-hidden="true" />;
}
