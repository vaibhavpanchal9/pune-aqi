// Words for times. The service speaks UTC; the page shows Indian time, whatever clock the reader's device has.
// These are the old page's functions, unchanged in what they give.

const IST = "Asia/Kolkata";
const formats = new Map<string, Intl.DateTimeFormat>();

function part(date: Date, options: Intl.DateTimeFormatOptions): string {
  const key = JSON.stringify(options);
  let format = formats.get(key);
  if (!format) {
    format = new Intl.DateTimeFormat("en-GB", { timeZone: IST, ...options });
    formats.set(key, format);
  }
  return format.format(date);
}

/** "Thursday" */
export const weekday = (d: Date): string => part(d, { weekday: "long" });

/** "Thu 24 Dec" */
export const shortDay = (d: Date): string =>
  `${part(d, { weekday: "short" })} ${part(d, { day: "numeric" })} ${part(d, { month: "short" })}`;

/** "24 December" */
export const dayMonth = (d: Date): string => `${part(d, { day: "numeric" })} ${part(d, { month: "long" })}`;

/** "16:00" */
export const clock = (d: Date): string => part(d, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/** The hour of the day in India, 0 to 23. */
export const hourOf = (d: Date): number => Number(part(d, { hour: "2-digit", hourCycle: "h23" }));

/** Night, on this page, is 18:00 to 06:00 in India. The chart shades those hours, and the picture of the air
    has no sun in them. */
export const isNight = (d: Date): boolean => hourOf(d) >= 18 || hourOf(d) < 6;

/** "11 November 2026", by the UTC date, as the README writes the model's dates. */
export const utcDay = (time: string): string =>
  (["day", "month", "year"] as const)
    .map((unit) => part(new Date(time), { [unit]: unit === "month" ? "long" : "numeric", timeZone: "UTC" }))
    .join(" ");

/** "4 in the afternoon" */
export function spokenHour(d: Date): string {
  const h = hourOf(d);
  if (h === 0) return "midnight";
  if (h === 12) return "noon";
  if (h < 5) return `${h} at night`;
  if (h < 12) return `${h} in the morning`;
  if (h < 17) return `${h - 12} in the afternoon`;
  if (h < 21) return `${h - 12} in the evening`;
  return `${h - 12} at night`;
}
