import fixed from "../text/fixed.json";
import { inHundred, miss } from "../text/sentences";
import styles from "./TwoBars.module.css";

/** Two bars: this model's average miss in green, and under it the miss of "same as now" in grey, each with
    its number at its end. `longest` is the longest miss among the bars that stand together, so that bars
    of two records can be compared by eye. */
export function MissBars({ model, naive, longest }: { model: number; naive: number; longest: number }) {
  const share = (value: number) => ({ "--share": (value / longest).toFixed(4) }) as React.CSSProperties;
  return (
    <div>
      <p className={styles.bar}>
        <span className={styles.who}>{fixed.thisModel}</span>
        <span className={styles.rail}>
          <span className={styles.model} style={share(model)} />
          <span className={styles.value}>{miss(model)}</span>
        </span>
      </p>
      <p className={styles.bar}>
        <span className={styles.who}>{fixed.sameAsNow}</span>
        <span className={styles.rail}>
          <span className={styles.naive} style={share(naive)} />
          <span className={styles.value}>{miss(naive)}</span>
        </span>
      </p>
    </div>
  );
}

/** Out of 100: the filled part is the share of readings that fell inside the range. The upright mark is the aim, 80. */
export function InsideMeter({ share }: { share: number }) {
  return (
    <p className={styles.rail}>
      <span className={styles.track}>
        <span className={styles.fill} style={{ width: `${(100 * share).toFixed(1)}%` }} />
        <span className={styles.aim} />
      </span>
      <span className={styles.value}>{inHundred(share)}</span>
    </p>
  );
}
