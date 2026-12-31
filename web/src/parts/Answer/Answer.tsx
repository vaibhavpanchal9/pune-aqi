import type { Answers, ForecastRow } from "../../api/types";
import { AirPicture } from "../../explain/AirPicture";
import { Plain, PlainRow } from "../../explain/Plain";
import { ScaleMeter } from "../../explain/ScaleMeter";
import { TenDots } from "../../explain/TenDots";
import { whole } from "../../logic/numbers";
import { isNight } from "../../logic/time";
import approved from "../../text/approved.json";
import fixed from "../../text/fixed.json";
import {
  lastForecastSentence,
  levelSentence,
  lowestHighestSentence,
  rangeSentence,
  soFar,
  whenOf,
  writtenSentence,
} from "../../text/sentences";
import shared from "../parts.module.css";
import styles from "./Answer.module.css";
import { RecordGlance } from "./RecordGlance";

/** What the page says while it has no answers to show. */
export type Waiting =
  | { kind: "asking" }
  | { kind: "waking"; seconds: number } // the free server sleeps when nobody has asked for a while
  | { kind: "failed" } // no answer came
  | { kind: "refused" }; // the service does not serve this station

interface Props {
  /** null while there are no answers to show: `waiting` then says why */
  answers: Answers | null;
  waiting?: Waiting;
  sensorId: number;
  /** a model with one size has no smaller one to fall back on: the reason for an hour without a forecast differs */
  oneTier: boolean;
  /** which hour of the forecast is shown; the page starts at the one furthest ahead */
  picked: number;
  /** the saved copy is Pashan's, so it is offered for the default station only */
  isDefault?: boolean;
  /** the sheet itself: the page moves the keyboard's focus here when a pressed button leaves the page */
  sheet?: React.Ref<HTMLElement>;
  onRetry?: () => void;
  onShowSaved?: () => void;
}

/** The first screen: the forecast for one hour, what it means on India's scale, its range, when it was
    written down, and how the forecasts have done so far. Or, while there is nothing to show, why. */
export function Answer({
  answers,
  waiting = { kind: "asking" },
  sensorId,
  oneTier,
  picked,
  isDefault = true,
  sheet,
  onRetry,
  onShowSaved,
}: Props) {
  if (!answers) {
    return (
      <section className={styles.answer} aria-label={fixed.forecastLabel} ref={sheet} tabIndex={-1}>
        <div className={styles.plain} role="status">
          {waiting.kind === "asking" && <p className={styles.headline}>{fixed.asking}</p>}
          {waiting.kind === "waking" && (
            <>
              <p className={styles.headline}>{fixed.waking}</p>
              {/* The count changes every second. Inside this status it would be read out again each time,
                  with the whole sentence. So the count is marked as not to be announced: a screen reader
                  says the sentence once, and the count can still be read like any other text. */}
              <p className={styles.reason}>
                {fixed.wakingWhy} <span aria-live="off">{soFar(waiting.seconds)}</span>
              </p>
            </>
          )}
          {waiting.kind === "refused" && <p className={styles.headline}>{approved.refused}</p>}
          {waiting.kind === "failed" && (
            <>
              <p className={styles.headline}>{fixed.noAnswer}</p>
              <p className={styles.reason}>{isDefault ? fixed.noAnswerWhy : fixed.noAnswerWhyOther}</p>
            </>
          )}
        </div>
        {/* The saved copy is offered when no answer came, and also while the service wakes, from the third
            second on: a visitor need not wait out a sleeping server to see what the page shows. */}
        {(waiting.kind === "failed" || (waiting.kind === "waking" && isDefault)) && (
          <p className={styles.actions}>
            {waiting.kind === "failed" && (
              <button type="button" className={shared.button} onClick={onRetry}>
                {fixed.tryAgain}
              </button>
            )}
            {isDefault && (
              <button type="button" className={`${shared.button} ${shared.quiet}`} onClick={onShowSaved}>
                {fixed.showSaved}
              </button>
            )}
          </p>
        )}
      </section>
    );
  }
  const hours = answers.forecast.forecasts;
  const row = hours[Math.min(Math.max(picked, 0), hours.length - 1)];
  return (
    <section className={styles.answer} aria-label={fixed.forecastLabel} ref={sheet} tabIndex={-1}>
      {row ? (
        <Hour row={row} hours={hours} />
      ) : (
        <NothingAhead answers={answers} sensorId={sensorId} oneTier={oneTier} />
      )}
      {answers.stats && <RecordGlance stats={answers.stats} />}
    </section>
  );
}

function Hour({ row, hours }: { row: ForecastRow; hours: ForecastRow[] }) {
  // The page leads with one hour. This says what all the forecasts on file hold, so that the one number is
  // not taken for the whole day. It speaks of all of them, and stays as it is when another hour is picked.
  const across = lowestHighestSentence(hours);
  return (
    <div className={styles.hour}>
      <div className={styles.number}>
        <p className={styles.when}>{whenOf(row)}</p>
        <p className={styles.about}>
          <span className={styles.around}>{fixed.around}</span> <span className={styles.point}>{whole(row.point)}</span>
          <span className={styles.unit}>{fixed.unit}</span>
        </p>
        {across && <p className={styles.across}>{across}</p>}
      </div>
      <div className={styles.picture}>
        <AirPicture point={row.point} night={isNight(new Date(row.target_time))} />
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
      <div className={styles.words}>
        <PlainRow>
          <Plain ask={approved.askPm25}>{approved.plainPm25}</Plain>
          <Plain ask={approved.askUnit}>{approved.plainUnit}</Plain>
          <Plain ask={approved.askRange}>{approved.plainRange}</Plain>
        </PlainRow>
      </div>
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
