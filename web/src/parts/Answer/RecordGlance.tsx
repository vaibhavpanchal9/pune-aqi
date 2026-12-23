import type { Stats } from "../../api/types";
import fixed from "../../text/fixed.json";
import { hoursLabel, inHundred, liveLabel, miss, recordIntro, recordOf, testLabel } from "../../text/sentences";
import styles from "./RecordGlance.module.css";

/** The record in one glance, under the answer: how far off the forecasts were, next to "same as now", and
    how many readings fell inside the range. Live from 24 checked hours on; before that the test's numbers,
    under their own name, and a sentence that says how many forecasts are checked so far. */
export function RecordGlance({ stats }: { stats: Stats }) {
  const { live, test, checked, shown, since } = recordOf(stats);
  const row =
    shown && live.mae !== null && live.persistence_mae !== null && live.coverage_80 !== null
      ? {
          label: liveLabel(since),
          small: hoursLabel(checked),
          model: live.mae,
          naive: live.persistence_mae,
          inside: live.coverage_80,
        }
      : test && test.coverage_served !== undefined
        ? {
            label: fixed.inTheTest,
            small: testLabel(test.n_served),
            model: test.mae_served,
            naive: test.persistence_served,
            inside: test.coverage_served,
          }
        : null;
  const longest = row ? Math.max(row.model, row.naive) : 1;
  const share = (value: number) => ({ "--share": (value / longest).toFixed(4) }) as React.CSSProperties;
  return (
    <div className={styles.glance}>
      <p className={styles.title}>{fixed.recordTitle}</p>
      {!shown && <p className={styles.intro}>{recordIntro(stats)}</p>}
      {row && (
        <div className={styles.row}>
          <p className={styles.which}>
            {row.label}
            <small>{row.small}</small>
          </p>
          <div>
            <p className={styles.label}>{fixed.missTitle}</p>
            <p className={styles.bar}>
              <span className={styles.who}>{fixed.thisModel}</span>
              <span className={styles.rail}>
                <span className={styles.model} style={share(row.model)} />
                <span className={styles.value}>{miss(row.model)}</span>
              </span>
            </p>
            <p className={styles.bar}>
              <span className={styles.who}>{fixed.sameAsNow}</span>
              <span className={styles.rail}>
                <span className={styles.naive} style={share(row.naive)} />
                <span className={styles.value}>{miss(row.naive)}</span>
              </span>
            </p>
          </div>
          <div>
            <p className={styles.label}>{fixed.insideTitle}</p>
            <p className={styles.rail}>
              <span className={styles.track}>
                <span className={styles.fill} style={{ width: `${(100 * row.inside).toFixed(1)}%` }} />
                <span className={styles.aim} />
              </span>
              <span className={styles.value}>{inHundred(row.inside)}</span>
            </p>
            <p className={styles.note}>{fixed.aim}</p>
          </div>
        </div>
      )}
    </div>
  );
}
