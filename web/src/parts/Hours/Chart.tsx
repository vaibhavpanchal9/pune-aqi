import { useEffect, useRef, useState } from "react";
import type { ForecastRow } from "../../api/types";
import { chartPlan, nearest } from "../../logic/chart";
import type { Slot } from "../../logic/hours";
import { whole } from "../../logic/numbers";
import fixed from "../../text/fixed.json";
import { chartSentence, chartValue, hourLabel } from "../../text/sentences";
import styles from "./Chart.module.css";

interface Props {
  slots: Slot[];
  hours: ForecastRow[];
  picked: number;
  /** whether a visitor picked this hour, or the page shows the one furthest ahead by itself */
  chosen?: boolean;
  /** `null` takes the pick away again: the page shows the hour furthest ahead */
  onPick: (place: number | null) => void;
}

/** The hours ahead as a drawing: the forecast as a line, its range as a shade around it, the levels of
    India's scale named at the side, the night as a faint shade. Over it lies a slider: moving along the
    chart, or the arrow keys, picks an hour, and the answer above changes with it.

    A pointer that only passes must not leave another hour behind. A mouse shows the hours it moves over,
    and when it leaves, the hour from before is back; a click keeps the hour under it. A finger that starts
    a scroll on the chart gets the hour from before back too, when the browser takes the touch for the scroll. */
export function Chart({ slots, hours, picked, chosen = false, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  // The hour to go back to, by its time: `null` is "no hour was picked", `undefined` is "nothing is held".
  const held = useRef<string | null | undefined>(undefined);
  // A finger is on the chart. The slider under it moves by its own arithmetic too, and says so: that is
  // not a choice. While the finger is down, only the place under it counts.
  const finger = useRef(false);
  useEffect(() => {
    const drawn = box.current;
    if (!drawn || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => setWidth(Math.max(300, Math.round(drawn.clientWidth))));
    watch.observe(drawn);
    return () => watch.disconnect();
  }, []);

  const plan = chartPlan(slots, hours, width);
  const row = hours[picked];
  if (!row) return null;
  const px = plan.at[picked] ?? plan.left;
  const [point, upper, lower] = [plan.y(row.point), plan.y(row.upper), plan.y(row.lower)];
  const onTheLeft = px > plan.right - 70; // near the right edge the numbers stand on the left of the mark
  const side = onTheLeft ? -12 : 12;
  const anchor = onTheLeft ? "end" : "start";
  const label = onTheLeft && px > plan.right - 40 ? "end" : px < plan.left + 40 ? "start" : "middle";
  const n = (value: number) => value.toFixed(1);

  /** The hour under the pointer is shown. It stays only if `keep` says so. */
  function pickAt(event: React.PointerEvent<HTMLInputElement>, keep = false) {
    const edge = event.currentTarget.getBoundingClientRect();
    if (edge.width === 0) return;
    const place = nearest(plan.at, ((event.clientX - edge.left) * plan.width) / edge.width);
    onPick(place);
    if (keep) held.current = hours[place]?.target_time ?? null;
  }

  /** Remember the hour that is shown now, before a pointer shows another one. */
  function hold() {
    if (held.current === undefined) held.current = chosen && row ? row.target_time : null;
  }

  /** The pointer is gone without having chosen: the hour from before is shown again. */
  function giveBack() {
    const before = held.current;
    held.current = undefined;
    if (before === undefined) return;
    const place = before === null ? -1 : hours.findIndex((one) => one.target_time === before);
    onPick(place >= 0 ? place : null);
  }

  return (
    <div className={styles.chart} ref={box}>
      <svg
        viewBox={`0 0 ${plan.width} ${plan.height}`}
        role="img"
        aria-label={chartSentence(hours.length, slots.length)}
      >
        {plan.nights.map((night) => (
          <g key={night.from}>
            <rect
              className={styles.night}
              x={n(night.from)}
              y={plan.top}
              width={n(night.to - night.from)}
              height={plan.bottom - plan.top}
            />
            {night.named && (
              <text className={styles.zone} x={n(night.from + 8)} y={plan.bottom - 8}>
                {fixed.night}
              </text>
            )}
          </g>
        ))}
        {plan.lines.map((line) => (
          <g key={line.value}>
            <line className={styles.grid} x1={plan.left} x2={plan.right} y1={n(line.y)} y2={n(line.y)} />
            <text className={styles.num} x={plan.left - 8} y={n(line.y + 4)} textAnchor="end">
              {line.value}
            </text>
            {line.level && (
              <text className={styles.zone} x={plan.right + 10} y={n(line.levelY + 4)}>
                {line.level}
              </text>
            )}
          </g>
        ))}
        <text className={styles.zone} x={plan.left - 26} y={plan.top - 16}>
          {fixed.unit}
        </text>
        {plan.ticks.map((tick) => (
          <g key={tick.x}>
            <text className={styles.num} x={n(tick.x)} y={plan.bottom + 18} textAnchor="middle">
              {tick.clock}
            </text>
            {tick.day && (
              <text className={styles.zone} x={n(tick.x)} y={plan.bottom + 35} textAnchor="middle">
                {tick.day}
              </text>
            )}
          </g>
        ))}
        {plan.pieces.map((piece) =>
          piece.alone ? (
            <line
              key={piece.line}
              className={styles.span}
              x1={n(piece.alone.x)}
              x2={n(piece.alone.x)}
              y1={n(piece.alone.from)}
              y2={n(piece.alone.to)}
            />
          ) : (
            <g key={piece.line}>
              <polygon className={styles.band} points={piece.band} />
              <polyline className={styles.line} points={piece.line} />
            </g>
          ),
        )}
        {plan.hollow.map((mark) => (
          <circle key={mark.x} className={styles.other} cx={n(mark.x)} cy={n(mark.y)} r="4" />
        ))}
        <g>
          <line className={styles.cross} x1={n(px)} x2={n(px)} y1={plan.top - 6} y2={plan.bottom} />
          <line className={styles.span} x1={n(px)} x2={n(px)} y1={n(upper)} y2={n(lower)} />
          <circle className={styles.dot} cx={n(px)} cy={n(point)} r="5.5" />
          <text className={styles.pick} x={n(px)} y={plan.top - 14} textAnchor={label}>
            {hourLabel(row.target_time)}
          </text>
          <text className={styles.big} x={n(px + side)} y={n(point + 7)} textAnchor={anchor}>
            {whole(row.point)}
          </text>
          {point - upper > 24 && (
            <text className={styles.num} x={n(px + side)} y={n(upper + 2)} textAnchor={anchor}>
              {whole(row.upper)}
            </text>
          )}
          {lower - point > 20 && (
            <text className={styles.num} x={n(px + side)} y={n(lower + 8)} textAnchor={anchor}>
              {whole(row.lower)}
            </text>
          )}
        </g>
      </svg>
      <input
        className={styles.slider}
        type="range"
        aria-label={fixed.chartLabel}
        aria-valuetext={chartValue(row)}
        min={0}
        max={hours.length - 1}
        step={1}
        value={picked}
        onChange={(event) => {
          if (finger.current) return; // the slider's own move under a finger: see `finger`
          const place = Number(event.currentTarget.value);
          onPick(place); // the keys choose: there is nothing to give back
          if (held.current !== undefined) held.current = hours[place]?.target_time ?? null;
        }}
        onPointerEnter={(event) => {
          if (event.pointerType === "mouse") hold();
        }}
        onPointerDown={(event) => {
          event.preventDefault(); // the place under the pointer decides, not the slider's own arithmetic
          event.currentTarget.focus();
          finger.current = event.pointerType !== "mouse";
          hold();
          pickAt(event, event.pointerType === "mouse"); // a click chooses; a touch may still become a scroll
        }}
        onPointerMove={(event) => {
          if (event.pointerType === "mouse") hold();
          if (event.pointerType === "mouse" || event.buttons) pickAt(event);
        }}
        onPointerUp={(event) => {
          // A mouse button let go chooses the hour under it: the end of a drag too. A lifted finger was a tap
          // or the end of a drag along the chart, and the hour it picked stays.
          finger.current = false;
          if (event.pointerType === "mouse") pickAt(event, true);
          else held.current = undefined;
        }}
        onPointerCancel={() => {
          finger.current = false;
          giveBack();
        }}
        onPointerLeave={(event) => {
          finger.current = false;
          if (event.pointerType === "mouse") giveBack();
        }}
      />
    </div>
  );
}
