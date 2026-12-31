import approved from "../text/approved.json";
import styles from "./AirPicture.module.css";

const WIDTH = 600;
const HEIGHT = 200;

interface Speck {
  id: number;
  x: number;
  y: number;
  r: number;
}

// The same specks in the same places every time: a small generator of numbers that only look random.
// The list grows as far as the highest forecast asked for needs. A speck, once placed, never moves.
const PLACED: Speck[] = [];
let state = 20261224;
function next(): number {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

function scatter(count: number): Speck[] {
  while (PLACED.length < count) {
    PLACED.push({
      id: PLACED.length,
      x: Math.round((8 + next() * (WIDTH - 16)) * 10) / 10,
      y: Math.round((8 + next() * 150) * 10) / 10,
      r: Math.round((1.7 + next() * 1.2) * 10) / 10,
    });
  }
  return PLACED.slice(0, count);
}

/** A colour between two colours: 0 gives the first, 1 the second. */
function mix(from: string, to: string, share: number): string {
  const channel = (hex: string, at: number) => Number.parseInt(hex.slice(at, at + 2), 16);
  return `#${[1, 3, 5]
    .map((at) => Math.round(channel(from, at) + (channel(to, at) - channel(from, at)) * share))
    .map((value) => value.toString(16).padStart(2, "0"))
    .join("")}`;
}

/** How hazy the picture is for a forecast: 0 is clear, 1 is thick haze. */
export const hazeOf = (point: number): number => Math.min(Math.max((point - 20) / 130, 0), 1);

/** How many specks of dust the picture shows: one for each microgram of the number the page shows, the
    rounded forecast. Every one is drawn, however many there are. */
export const specksOf = (point: number): number => Math.max(Math.round(point), 0);

/** What the picture says about its specks. */
export function captionOf(specks: number): string {
  if (specks === 0) return approved.noSpecks;
  if (specks === 1) return approved.oneSpeck;
  return specks + approved.specks;
}

/** The air as a picture. The hills behind fade as the forecast rises, and there is one speck of dust for
    each microgram. The number and the name of the level are in the text beside it. For an hour of the
    night the picture has no sun: the chart shades the same hours as night. */
export function AirPicture({ point, night = false }: { point: number; night?: boolean }) {
  const haze = hazeOf(point);
  const specks = specksOf(point);
  const sky = mix("#fcfaf2", "#eadfc4", haze);
  return (
    <figure className={styles.figure}>
      <svg
        className={styles.picture}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="xMidYMax slice"
        aria-hidden="true"
      >
        <rect width={WIDTH} height={HEIGHT} fill={sky} />
        {!night && <circle cx="468" cy="58" r="24" fill={mix("#e3bd5b", sky, 0.2 + 0.65 * haze)} />}
        <path
          d="M0 128 C60 98 112 94 162 116 S252 82 322 108 S432 90 502 110 S572 102 600 108 V200 H0 Z"
          fill={mix("#c6d1b2", sky, 0.1 + 0.75 * haze)}
        />
        <path
          d="M0 150 C80 122 152 130 222 146 S342 120 422 142 S542 132 600 140 V200 H0 Z"
          fill={mix("#9db07f", sky, 0.6 * haze)}
        />
        <g fill={mix("#6e7a5c", sky, 0.45 * haze)}>
          <rect x="318" y="134" width="16" height="30" />
          <rect x="338" y="124" width="22" height="40" />
          <rect x="364" y="140" width="14" height="24" />
          <rect x="382" y="118" width="18" height="46" />
          <rect x="404" y="136" width="26" height="28" />
          <rect x="434" y="128" width="14" height="36" />
          <rect x="452" y="142" width="20" height="22" />
          <circle cx="96" cy="150" r="13" />
          <circle cx="116" cy="154" r="10" />
          <circle cx="212" cy="154" r="11" />
          <circle cx="538" cy="152" r="12" />
        </g>
        <path
          d="M0 168 C120 158 240 172 360 164 S520 170 600 162 V200 H0 Z"
          fill={mix("#5c6b2e", "#737a4c", 0.6 * haze)}
        />
        <g fill="#515b45" fillOpacity="0.6" data-specks={specks}>
          {scatter(specks).map((speck) => (
            <circle key={speck.id} cx={speck.x} cy={speck.y} r={speck.r} />
          ))}
        </g>
      </svg>
      <figcaption className={styles.caption}>{captionOf(specks)}</figcaption>
    </figure>
  );
}
