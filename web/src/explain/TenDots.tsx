import styles from "./TenDots.module.css";

const TEN = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"];

/** "Eight times in ten", drawn: ten dots, eight of them filled. The sentence beside it says it in words. */
export function TenDots({ filled = 8 }: { filled?: number }) {
  return (
    <span className={styles.dots} aria-hidden="true">
      {TEN.map((dot, at) => (
        <span key={dot} className={at < filled ? styles.full : styles.empty} />
      ))}
    </span>
  );
}
