import type { Answers, ForecastRow } from "../../api/types";
import { AirPicture } from "../../explain/AirPicture";
import { ScaleMeter } from "../../explain/ScaleMeter";
import { TenDots } from "../../explain/TenDots";
import { whole } from "../../logic/numbers";
import fixed from "../../text/fixed.json";
import { lastForecastSentence, levelSentence, rangeSentence, whenOf, writtenSentence } from "../../text/sentences";
import styles from "./Answer.module.css";
import { RecordGlance } from "./RecordGlance";

interface Props {
  /** null while the service has not answered yet */
  answers: Answers | null;
  sensorId: number;
  /** a model with one size has no smaller one to fall back on: the reason for an hour without a forecast differs */
  oneTier: boolean;
  /** which hour of the forecast is shown; the page starts at the one furthest ahead */
  picked: number;
}

/** The first screen: the forecast for one hour, what it means on India's scale, its range, when it was
    written down, and how the forecasts have done so far. */
export function Answer({ answers, sensorId, oneTier, picked }: Props) {
  if (!answers) {
    return (
      <section className={styles.answer} aria-label={fixed.forecastLabel}>
        <div className={styles.plain}>
          <p className={styles.headline}>{fixed.asking}</p>
        </div>
      </section>
    );
  }
  const hours = answers.forecast.forecasts;
  const row = hours[Math.min(Math.max(picked, 0), hours.length - 1)];
  return (
    <section className={styles.answer} aria-label={fixed.forecastLabel}>
      {row ? <Hour row={row} /> : <NothingAhead answers={answers} sensorId={sensorId} oneTier={oneTier} />}
      {answers.stats && <RecordGlance stats={answers.stats} />}
    </section>
  );
}

function Hour({ row }: { row: ForecastRow }) {
  return (
    <div className={styles.hour}>
      <div className={styles.number}>
        <p className={styles.when}>{whenOf(row)}</p>
        <p className={styles.about}>
          <span className={styles.around}>{fixed.around}</span> <span className={styles.point}>{whole(row.point)}</span>
          <span className={styles.unit}>{fixed.unit}</span>
        </p>
      </div>
      <div className={styles.picture}>
        <AirPicture point={row.point} />
      </div>
      <div className={styles.level}>
        <p className={styles.sentence}>{levelSentence(row)}</p>
        <ScaleMeter point={row.point} lower={row.lower} upper={row.upper} />
        <p className={styles.note}>{fixed.scaleNote}</p>
      </div>
      <div className={styles.range}>
        <p className={styles.sentence}>{rangeSentence(row)}</p>
        <TenDots />
      </div>
      <p className={styles.written}>{writtenSentence(row)}</p>
    </div>
  );
}

function NothingAhead({ answers, sensorId, oneTier }: { answers: Answers; sensorId: number; oneTier: boolean }) {
  const last = lastForecastSentence(answers.status, sensorId);
  return (
    <div className={styles.plain}>
      <p className={styles.headline}>{fixed.nothingAhead}</p>
      <p className={styles.reason}>{oneTier ? fixed.nothingAheadOneTier : fixed.nothingAheadSeveralTiers}</p>
      {last && <p className={styles.reason}>{last}</p>}
    </div>
  );
}
