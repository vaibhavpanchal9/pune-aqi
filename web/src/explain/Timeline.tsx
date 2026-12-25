import type { ForecastRow } from "../api/types";
import approved from "../text/approved.json";
import fixed from "../text/fixed.json";
import { hourLabel } from "../text/sentences";
import styles from "./Timeline.module.css";

/** "Written, then checked": the life of the forecast for one hour, as four points on a line. The reading it
    starts from, when it was written down, the hour it is for, and the check when that hour's reading arrives.
    It shows times only, never a value: not the forecast's, and not a measured one. */
export function Timeline({ row, horizonHours }: { row: ForecastRow; horizonHours: number }) {
  const target = new Date(row.target_time).getTime();
  const points = [
    { what: approved.timelineFrom, when: hourLabel(target - horizonHours * 3600000) },
    { what: fixed.thWritten, when: hourLabel(row.issued_at) },
    { what: approved.timelineFor, when: hourLabel(target) },
    { what: approved.timelineChecked, when: null },
  ];
  return (
    <div className={styles.timeline}>
      <h3 className={styles.title}>{approved.timelineTitle}</h3>
      <ol className={styles.points}>
        {points.map((point) => (
          <li key={point.what} className={point.when ? undefined : styles.open}>
            <span className={styles.what}>{point.what}</span>
            {point.when && <span className={styles.when}>{point.when}</span>}
          </li>
        ))}
      </ol>
    </div>
  );
}
