import styles from "./Plain.module.css";

/** Plain words on tap: a question that opens two lines of plain words under it, by a tap, a click or Enter.
    The browser's own fold does the work, so a keyboard and a screen reader get it too. */
export function Plain({ ask, children }: { ask: string; children: React.ReactNode }) {
  return (
    <details className={styles.plain}>
      <summary>{ask}</summary>
      <p>{children}</p>
    </details>
  );
}

/** A few such questions side by side. */
export function PlainRow({ children }: { children: React.ReactNode }) {
  return <div className={styles.row}>{children}</div>;
}
