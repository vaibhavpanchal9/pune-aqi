// India's scale for PM2.5: up to 30 is "Good", up to 60 "Satisfactory", and so on.
// The scale is defined for 24-hour averages. The page applies it to single hours, as a guide, and says so.

export interface Level {
  /** the highest value that still belongs to this level */
  top: number;
  name: string;
}

export const SCALE: readonly Level[] = [
  { top: 30, name: "Good" },
  { top: 60, name: "Satisfactory" },
  { top: 90, name: "Moderate" },
  { top: 120, name: "Poor" },
  { top: 250, name: "Very poor" },
  { top: Number.POSITIVE_INFINITY, name: "Severe" },
];

/** Which level a value is in. The page asks with the rounded forecast, the number it shows. */
export function levelOf(value: number): number {
  const at = SCALE.findIndex((level) => value <= level.top);
  return at === -1 ? SCALE.length - 1 : at;
}

export const category = (value: number): string => (SCALE[levelOf(value)] as Level).name;

// Where the last level, which has no upper end, stops on the meter.
const DRAWN_TOP = 500;

/** Where a value sits on the meter, from 0 (its left end) to 1. Every level gets the same width. */
export function placeOnMeter(value: number): number {
  const v = Math.min(Math.max(value, 0), DRAWN_TOP);
  const at = levelOf(v);
  const from = at === 0 ? 0 : (SCALE[at - 1] as Level).top;
  const to = Math.min((SCALE[at] as Level).top, DRAWN_TOP);
  return (at + (v - from) / (to - from)) / SCALE.length;
}
