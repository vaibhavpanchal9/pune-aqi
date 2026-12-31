import type { Forecast } from "../../api/types";
import { hoursAhead, withoutForecast } from "../../logic/hours";
import { whole } from "../../logic/numbers";
import fixed from "../../text/fixed.json";
import { gapsSentence, hourLabel, hoursTitle, modelName } from "../../text/sentences";
import shared from "../parts.module.css";
import { Chart } from "./Chart";

interface Props {
  forecast: Forecast;
  oneTier: boolean;
  picked: number;
  /** whether a visitor picked this hour, or the page shows the one furthest ahead by itself */
  chosen?: boolean;
  /** `null` takes the pick away again */
  onPick: (place: number | null) => void;
}

/** The hours ahead: how many of them have a forecast, the chart, the sentence that names the hours without
    a forecast and says why, and the same hours as a table that folds away. With no hour ahead it is not drawn. */
export function Hours({ forecast, oneTier, picked, chosen = false, onPick }: Props) {
  const hours = forecast.forecasts;
  if (hours.length === 0) return null;
  const slots = hoursAhead(forecast);
  const gaps = gapsSentence(withoutForecast(slots), oneTier);
  return (
    <section className={shared.part} aria-labelledby="hours-title">
      <h2 className={shared.heading} id="hours-title">
        {hoursTitle(hours.length, slots.length)}
      </h2>
      <p className={shared.note}>
        {fixed.hintLine} {fixed.hintRange} {fixed.hintMove} {fixed.skyHint}
      </p>
      {gaps && <p className={shared.note}>{gaps}</p>}
      <Chart slots={slots} hours={hours} picked={picked} chosen={chosen} onPick={onPick} />
      <details className={`${shared.fold} ${shared.wide}`}>
        <summary id="hours-table">{fixed.tableSummary}</summary>
        {/* On a narrow phone the table scrolls sideways inside this box. A box that scrolls must be reachable
              by keyboard, so it can take the focus, and it is named by the title it folds under. */}
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: a scrolling box needs the focus to be scrolled by keys */}
        <section className={shared.scroll} aria-labelledby="hours-table" tabIndex={0}>
          <table className={shared.table}>
            <thead>
              <tr>
                <th>{fixed.thHour}</th>
                <th className={shared.n}>{fixed.thForecast}</th>
                <th className={shared.n}>{fixed.thLow}</th>
                <th className={shared.n}>{fixed.thHigh}</th>
                <th>{fixed.thWritten}</th>
                <th>{fixed.thMadeBy}</th>
              </tr>
            </thead>
            <tbody>
              {slots.map((slot) =>
                slot.forecast ? (
                  <tr key={slot.time}>
                    <td>{hourLabel(slot.time)}</td>
                    <td className={shared.n}>{whole(slot.forecast.point)}</td>
                    <td className={shared.n}>{whole(slot.forecast.lower)}</td>
                    <td className={shared.n}>{whole(slot.forecast.upper)}</td>
                    <td>{hourLabel(slot.forecast.issued_at)}</td>
                    <td>{modelName(slot.forecast.tier)}</td>
                  </tr>
                ) : (
                  <tr key={slot.time}>
                    <td>{hourLabel(slot.time)}</td>
                    <td colSpan={5}>{fixed.noForecast}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </section>
      </details>
    </section>
  );
}
