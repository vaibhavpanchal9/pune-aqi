// How large is the built page, and is it inside its limits?
//
//   npm run build && npm run size
//   npm run size -- --write ../results/page_size_<the day>.txt     the same, and the lines go into that file
//
// JavaScript and styles are counted as a browser receives them, gzipped. Font files are counted as
// they are: woff2 is compressed already. Source maps are not counted: a browser fetches them only
// when its developer tools are open.
//
// A first visit loads what dist/index.html names. The saved copy is three more small scripts, fetched only
// when the button for it is shown (a wait of three seconds, or no answer): they are counted apart, and the
// saved answers must be nowhere else.
// The build must hold nothing of the states of development: they show made-up numbers.
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const DIST = fileURLToPath(new URL("../dist/", import.meta.url));
// The limits were set on 25 December 2026, when the whole page was built: what the build weighed then
// (JavaScript 84,219, styles 4,067, fonts 78,932) plus a tenth, rounded up to the next hundred, and
// never above the ceilings of the plan (100,000, 12,000 and 90,000). A build that grows past them fails CI.
const LIMITS = { JavaScript: 92_700, styles: 4_500, fonts: 86_900 };

function files(folder) {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const all = files(DIST);
const html = readFileSync(join(DIST, "index.html"), "utf8");
const named = (file) => html.includes(file.slice(DIST.length));
const gzip = (list) => list.reduce((sum, file) => sum + gzipSync(readFileSync(file), { level: 9 }).length, 0);
const scripts = all.filter((file) => file.endsWith(".js"));
const first = scripts.filter(named);
const later = scripts.filter((file) => !named(file));
const sizes = {
  JavaScript: gzip(first),
  styles: gzip(all.filter((file) => file.endsWith(".css"))),
  fonts: all.filter((file) => file.endsWith(".woff2")).reduce((sum, file) => sum + statSync(file).size, 0),
};

// Every line is printed, and kept: with `--write <file>` the same lines go into that file, for the README.
const lines = [];
const say = (line) => {
  lines.push(line);
  console.log(line);
};
let over = 0;
for (const [what, bytes] of Object.entries(sizes)) {
  const limit = LIMITS[what];
  if (bytes > limit) over += 1;
  say(
    `${what.padEnd(11)} ${String(bytes).padStart(7)} bytes   limit ${String(limit).padStart(7)}   ${bytes > limit ? "TOO LARGE" : "ok"}`,
  );
}

// The saved answers are for the tests, for `npm run dev`, and for the saved copy. In the build they may be
// in the scripts that load later, and in no script of a first visit: words that only the saved answers
// hold, and no code of the page, must not be there.
const ONLY_IN_ANSWERS = ["mean_issue_delay_hours", "upstream_lag_after_hours", "residual_ratio", "Panchawati_Pashan"];
const holds = (file) => ONLY_IN_ANSWERS.some((word) => readFileSync(file, "utf8").includes(word));
const carried = first.filter(holds);
if (carried.length) {
  over += 1;
  say(`a saved answer is inside a first visit: ${carried.map((file) => file.slice(DIST.length)).join(", ")}`);
} else {
  say("saved answers inside a first visit: none");
}
const other = later.filter((file) => !holds(file));
if (later.length !== 3 || other.length) {
  over += 1;
  say(
    `expected three later scripts, the saved copy's answers, and found: ${later.map((file) => file.slice(DIST.length)).join(", ")}`,
  );
} else {
  say(`the saved copy ${String(gzip(later)).padStart(7)} bytes   three scripts, fetched only when its button is shown`);
}
// The states of development (src/api/saved-dev.ts, with the made-up numbers of src/made-up.ts) must not be in
// the build: on the live page no word in the address may show a made-up number. So no script of the build may
// hold their words, and no source map may name their files.
const DEV_WORDS = ["made to give no answer", "checked-5", "no-answer"];
const DEV_FILES = /saved-dev|made-up/;
const dev = [
  ...scripts.filter((file) => DEV_WORDS.some((word) => readFileSync(file, "utf8").includes(word))),
  ...all
    .filter((file) => file.endsWith(".map"))
    .filter((file) => JSON.parse(readFileSync(file, "utf8")).sources.some((source) => DEV_FILES.test(source))),
];
if (dev.length) over += 1;
say(`the states of development inside the build: ${dev.map((file) => file.slice(DIST.length)).join(", ") || "none"}`);
const page = gzip([join(DIST, "index.html")]);
say(`the page    ${String(page).padStart(7)} bytes`);
say(`in all      ${String(page + sizes.JavaScript + sizes.styles + sizes.fonts).padStart(7)} bytes for a first visit`);
// For comparison, while it is in the repository: the old page is one file that holds its script, its
// typefaces and its saved copy. It is counted the same way and decides nothing.
const OLD = fileURLToPath(new URL("../../docs/index.html", import.meta.url));
if (existsSync(OLD)) {
  say(`the old page ${String(gzip([OLD])).padStart(6)} bytes for a first visit, as one file (docs/index.html)`);
}
const write = process.argv.indexOf("--write");
if (write > 0 && process.argv[write + 1]) {
  const head = [
    "The size of the built page, as web/scripts/size.mjs printed it.",
    "Made by: cd web && npm run build && node scripts/size.mjs --write <this file>",
    "JavaScript, styles and the page are counted as a browser receives them (gzip). Font files are counted as they are.",
    "",
  ];
  writeFileSync(process.argv[write + 1], `${[...head, ...lines].join("\n")}\n`);
}
process.exit(over ? 1 : 0);
