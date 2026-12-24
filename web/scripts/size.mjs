// How large is the built page, and is it inside its limits?
//
//   npm run build && npm run size
//
// JavaScript and styles are counted as a browser receives them, gzipped. Font files are counted as
// they are: woff2 is compressed already. Source maps are not counted: a browser fetches them only
// when its developer tools are open. The limits are the ceilings of docs/decisions.md (2026-12-24).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

// fileURLToPath, not .pathname: a folder name with a blank in it would come out as "%20".
const DIST = fileURLToPath(new URL("../dist/", import.meta.url));
const LIMITS = { JavaScript: 100_000, styles: 12_000, fonts: 90_000 };

function files(folder) {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const all = files(DIST);
const gzipped = (ending) =>
  all.filter((f) => f.endsWith(ending)).reduce((sum, f) => sum + gzipSync(readFileSync(f), { level: 9 }).length, 0);
const plain = (ending) => all.filter((f) => f.endsWith(ending)).reduce((sum, f) => sum + statSync(f).size, 0);
const sizes = { JavaScript: gzipped(".js"), styles: gzipped(".css"), fonts: plain(".woff2") };

let over = 0;
for (const [what, bytes] of Object.entries(sizes)) {
  const limit = LIMITS[what];
  if (bytes > limit) over += 1;
  console.log(
    `${what.padEnd(11)} ${String(bytes).padStart(7)} bytes   limit ${String(limit).padStart(7)}   ${bytes > limit ? "TOO LARGE" : "ok"}`,
  );
}
// The saved answers are for the tests and for `npm run dev`. None of them may travel in the built page:
// words that only the saved answers hold, and no code of the page, must not be in any built script.
const ONLY_IN_ANSWERS = ["mean_issue_delay_hours", "upstream_lag_after_hours", "residual_ratio", "Panchawati_Pashan"];
const carried = all
  .filter((f) => f.endsWith(".js"))
  .filter((f) => ONLY_IN_ANSWERS.some((name) => readFileSync(f, "utf8").includes(name)));
if (carried.length) {
  over += 1;
  console.log(`a saved answer is inside the build: ${carried.map((f) => f.slice(DIST.length)).join(", ")}`);
} else {
  console.log("saved answers inside the build: none");
}
const page = gzipped(".html");
console.log(`the page    ${String(page).padStart(7)} bytes`);
console.log(
  `in all      ${String(page + sizes.JavaScript + sizes.styles + sizes.fonts).padStart(7)} bytes for a first visit`,
);
process.exit(over ? 1 : 0);
