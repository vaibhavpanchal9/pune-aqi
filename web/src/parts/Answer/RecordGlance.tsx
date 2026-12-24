import type { Stats } from "../../api/types";
import { InsideMeter, MissBars } from "../../explain/TwoBars";
import fixed from "../../text/fixed.json";
import { hoursLabel, liveLabel, recordIntro, recordOf, testLabel } from "../../text/sentences";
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
            <MissBars model={row.model} naive={row.naive} longest={Math.max(row.model, row.naive)} />
          </div>
          <div>
            <p className={styles.label}>{fixed.insideTitle}</p>
            <InsideMeter share={row.inside} />
            <p className={styles.note}>{fixed.aim}</p>
          </div>
        </div>
      )}
    </div>
  );
}
