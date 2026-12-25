import type { ForecastRow, Stats } from "../../api/types";
import { Plain, PlainRow } from "../../explain/Plain";
import { Timeline } from "../../explain/Timeline";
import { InsideMeter, MissBars } from "../../explain/TwoBars";
import { thousands } from "../../logic/numbers";
import { recordOf, tierRows } from "../../logic/record";
import approved from "../../text/approved.json";
import fixed from "../../text/fixed.json";
import {
  availabilitySentence,
  hoursLabel,
  inHundred,
  liveLabel,
  miss,
  modelName,
  recordIntro,
  ruleInsideSentence,
  ruleMissSentence,
  testLabel,
} from "../../text/sentences";
import { recordNoteOf } from "../../text/stations";
import shared from "../parts.module.css";
import styles from "./Record.module.css";

interface Props {
  /** null when the record did not arrive */
  stats: Stats | null;
  sensorId: number;
  /** the hour that is picked, for "written, then checked"; null when no hour is ahead */
  row: ForecastRow | null;
  horizonHours: number;
}

/** How it has done so far: the live record next to the test's, the notes that belong to them, the life of
    one forecast as a line, and the same record for each size of the model. A record's numbers are shown
    only from 24 checked hours on. */
export function Record({ stats, sensorId, row, horizonHours }: Props) {
  if (!stats) {
    return (
      <section className={shared.part} aria-labelledby="record-title">
        <h2 className={shared.heading} id="record-title">
          {fixed.recordTitle}
        </h2>
        <p className={shared.text}>{fixed.recordMissing}</p>
      </section>
    );
  }
  const { live, test, checked, shown, short, since } = recordOf(stats);
  const liveRow =
    shown && live.mae !== null && live.persistence_mae !== null && live.coverage_80 !== null
      ? {
          label: liveLabel(since),
          small: hoursLabel(checked),
          model: live.mae,
          naive: live.persistence_mae,
          inside: live.coverage_80,
        }
      : null;
  const testRow = test
    ? {
        label: fixed.inTheTest,
        small: testLabel(test.n_served),
        model: test.mae_served,
        naive: test.persistence_served,
        inside: test.coverage_served,
      }
    : null;
  const rows = [liveRow, testRow].flatMap((one) => (one ? [one] : []));
  const longest = Math.max(1, ...rows.flatMap((one) => [one.model, one.naive]));
  const [ruleMiss, ruleInside, stationNote] = [
    ruleMissSentence(test),
    ruleInsideSentence(test),
    recordNoteOf(sensorId),
  ];
  const tiers = tierRows(stats);
  return (
    <section className={shared.part} aria-labelledby="record-title">
      <h2 className={shared.heading} id="record-title">
        {fixed.recordTitle}
      </h2>
      <p className={shared.text}>{recordIntro(stats)}</p>
      {short && <p className={shared.note}>{fixed.recordShort}</p>}

      <h3 className={shared.sub}>{fixed.missTitle}</h3>
      <p className={styles.key}>
        <span>
          <i aria-hidden="true" />
          {fixed.thisModel}
        </span>
        <span>
          <i className={styles.naive} aria-hidden="true" />
          {fixed.sameAsNowKey}
        </span>
      </p>
      <PlainRow>
        <Plain ask={approved.askMiss}>{approved.plainMiss}</Plain>
        <Plain ask={approved.askSame}>{approved.plainSame}</Plain>
      </PlainRow>
      {rows.map((one) => (
        <div className={styles.pair} key={one.label}>
          <p className={styles.which}>
            {one.label}
            <small>{one.small}</small>
          </p>
          <MissBars model={one.model} naive={one.naive} longest={longest} />
        </div>
      ))}
      {ruleMiss && <p className={shared.note}>{ruleMiss}</p>}

      <h3 className={shared.sub}>{fixed.insideTitle}</h3>
      <p className={styles.key}>
        <span>{fixed.aim}</span>
      </p>
      {rows.map((one) =>
        one.inside === undefined ? null : (
          <div className={styles.pair} key={one.label}>
            <p className={styles.which}>
              {one.label}
              <small>{one.small}</small>
            </p>
            <InsideMeter share={one.inside} />
          </div>
        ),
      )}
      {ruleInside && <p className={shared.note}>{ruleInside}</p>}

      {stationNote && <p className={shared.note}>{stationNote}</p>}
      <p className={shared.note}>{availabilitySentence(stats)}</p>
      <p className={shared.note}>{fixed.early}</p>

      {row && <Timeline row={row} horizonHours={horizonHours} />}

      {tiers.length > 0 && (
        <details className={`${shared.fold} ${styles.tiers}`}>
          <summary id="sizes-table">{fixed.tiersSummary}</summary>
          {/* On a narrow phone the table scrolls sideways inside this box. A box that scrolls must be reachable
              by keyboard, so it can take the focus, and it is named by the title it folds under. */}
          {/* biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling box needs the focus to be scrolled by keys */}
          <section className={shared.scroll} aria-labelledby="sizes-table" tabIndex={0}>
            <table className={shared.table}>
              <thead>
                <tr>
                  <th>{fixed.thModel}</th>
                  <th className={shared.n}>{fixed.thChecked}</th>
                  <th className={shared.n}>{fixed.thMiss}</th>
                  <th className={shared.n}>{fixed.thSame}</th>
                  <th className={shared.n}>{fixed.thInside}</th>
                </tr>
              </thead>
              <tbody>
                {tiers.map((tier) => (
                  <tr key={tier.tier}>
                    <td>{modelName(tier.tier)}</td>
                    <td className={shared.n}>{thousands(tier.checked)}</td>
                    {/* fewer than 24 checked hours: the count, and no number of the record */}
                    <td className={shared.n}>{tier.numbers ? miss(tier.numbers.miss) : ""}</td>
                    <td className={shared.n}>{tier.numbers ? miss(tier.numbers.same) : ""}</td>
                    <td className={shared.n}>{tier.numbers ? inHundred(tier.numbers.inside) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </details>
      )}
    </section>
  );
}
