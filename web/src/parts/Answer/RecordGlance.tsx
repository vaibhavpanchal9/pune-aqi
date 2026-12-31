import type { Stats } from "../../api/types";
import { InsideMeter, MissBars } from "../../explain/TwoBars";
import { glanceOf } from "../../logic/record";
import fixed from "../../text/fixed.json";
import { hoursLabel, liveLabel, recordIntro, recordOf, recordSentence, testLabel } from "../../text/sentences";
import styles from "./RecordGlance.module.css";

/** The record in one glance, under the answer: how far off the forecasts were, next to "same as now", and
    how many readings fell inside the range. Live from 24 checked hours on; before that the test's numbers,
    under their own name, and a sentence that says how many forecasts are checked so far.
    Over the bars one sentence says in words what the numbers say: of the same record, in the same numbers. */
export function RecordGlance({ stats }: { stats: Stats }) {
  const { shown, since } = recordOf(stats);
  const glance = glanceOf(stats);
  const said = recordSentence(stats);
  const live = glance?.from === "live";
  return (
    <div className={styles.glance}>
      <p className={styles.title}>{fixed.recordTitle}</p>
      {!shown && <p className={styles.intro}>{recordIntro(stats)}</p>}
      {said && <p className={styles.intro}>{said}</p>}
      {glance && (
        <div className={styles.row}>
          <p className={styles.which}>
            {live ? liveLabel(since) : fixed.inTheTest}
            <small>{live ? hoursLabel(glance.hours) : testLabel(glance.hours)}</small>
          </p>
          <div>
            <p className={styles.label}>{fixed.missTitle}</p>
            <MissBars model={glance.miss} naive={glance.same} longest={Math.max(glance.miss, glance.same)} />
          </div>
          <div>
            <p className={styles.label}>{fixed.insideTitle}</p>
            <InsideMeter share={glance.inside} />
            <p className={styles.note}>{fixed.aim}</p>
          </div>
        </div>
      )}
    </div>
  );
}
