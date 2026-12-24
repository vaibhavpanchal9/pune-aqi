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
  onPick: (place: number) => void;
}

/** The hours ahead as a drawing: the forecast as a line, its range as a shade around it, the levels of
    India's scale named at the side, the night as a faint shade. Over it lies a slider: moving along the
    chart, or the arrow keys, picks an hour, and the answer above changes with it. */
export function Chart({ slots, hours, picked, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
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

  function pickAt(event: React.PointerEvent<HTMLInputElement>) {
    const edge = event.currentTarget.getBoundingClientRect();
    if (edge.width === 0) return;
    onPick(nearest(plan.at, ((event.clientX - edge.left) * plan.width) / edge.width));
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
        onChange={(event) => onPick(Number(event.currentTarget.value))}
        onPointerDown={(event) => {
          event.preventDefault(); // the place under the pointer decides, not the slider's own arithmetic
          event.currentTarget.focus();
          pickAt(event);
        }}
        onPointerMove={(event) => {
          if (event.pointerType === "mouse" || event.buttons) pickAt(event);
        }}
      />
    </div>
  );
}
