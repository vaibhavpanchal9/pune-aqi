import { levelOf, placeOnMeter, SCALE } from "../logic/scale";
import styles from "./ScaleMeter.module.css";

interface Props {
  point: number;
  lower: number;
  upper: number;
}

const percent = (share: number): string => `${(100 * share).toFixed(2)}%`;

/** India's scale as a strip of its six levels, each with its name. A dot marks the forecast, and the line
    through it the range. The colours of the scale are used here and nowhere else on the page. */
export function ScaleMeter({ point, lower, upper }: Props) {
  const shown = Math.round(point); // the number the page shows decides the level
  const now = levelOf(shown);
  const from = placeOnMeter(lower);
  const to = placeOnMeter(upper);
  return (
    <div className={styles.meter}>
      <div className={styles.track} aria-hidden="true">
        <span className={styles.range} style={{ left: percent(from), width: percent(to - from) }} />
        <span className={styles.dot} style={{ left: percent(placeOnMeter(shown)) }} />
      </div>
      <ol className={styles.levels}>
        {SCALE.map((level, at) => (
          <li
            key={level.name}
            className={at === now ? styles.now : undefined}
            aria-current={at === now ? "true" : undefined}
          >
            <span className={styles.swatch} aria-hidden="true" />
            <span className={styles.name}>{level.name}</span>
            {Number.isFinite(level.top) && (
              <span className={styles.top} aria-hidden="true">
                {level.top}
              </span>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
