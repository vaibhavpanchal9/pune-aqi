import type { ForecastRow, Stats } from "../../api/types";
import { recordOf } from "../../logic/record";
import fixed from "../../text/fixed.json";
import links from "../../text/links.json";
import { ownLearnedSentence, ownRangeSentence, ownTestSentence } from "../../text/sentences";
import { hasOwnPart, losesOf } from "../../text/stations";
import shared from "../parts.module.css";

interface Props {
  sensorId: number;
  stationName: string;
  stats: Stats | null;
  /** the hour that is picked: the example for how wide the range is; null when no hour is ahead */
  row: ForecastRow | null;
}

/** Where it loses: what the model does not know, where it lost in the test, and, folded away under titles
    that already say their point, the weather test, the other stations, and what this station's forecast needs. */
export function Loses({ sensorId, stationName, stats, row }: Props) {
  const lost = losesOf(sensorId);
  const ownTest = stats ? ownTestSentence(recordOf(stats).test) : null;
  return (
    <section className={shared.part} aria-labelledby="loses-title">
      <h2 className={shared.heading} id="loses-title">
        {fixed.losesTitle}
      </h2>
      <p className={shared.text}>{fixed.losesWhy}</p>
      {lost && (
        <p className={shared.text}>
          {lost.words} {lost.link && <a href={links.readme}>{lost.link}</a>}
        </p>
      )}
      <details className={shared.fold}>
        <summary>{fixed.weatherTitle}</summary>
        <p>{fixed.weatherTest}</p>
      </details>
      <details className={shared.fold}>
        <summary>{fixed.stationsTitle}</summary>
        <p>
          {fixed.stationsTested} <a href={links.eightStations}>{fixed.stationsTestedLink}</a>
        </p>
      </details>
      {hasOwnPart(sensorId) && (
        <details className={shared.fold}>
          <summary>{fixed.ownTitle}</summary>
          <p>{ownLearnedSentence(stationName, stats)}</p>
          {ownTest && <p className={shared.text}>{ownTest}</p>}
          <p className={shared.text}>{fixed.ownNeeds}</p>
          <p className={shared.text}>
            {fixed.ownWide} {row && ownRangeSentence(row)} {fixed.ownCut}
          </p>
          <p className={shared.text}>{fixed.ownUnchecked}</p>
          <p className={shared.text}>{fixed.ownStart}</p>
        </details>
      )}
    </section>
  );
}
