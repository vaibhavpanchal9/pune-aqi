"""Builds the live page, docs/index.html, from its sources in page/.

    python build_page.py            write docs/index.html
    python build_page.py --check    change nothing: say whether docs/index.html is what the sources give
                                    (exit code 1 if it is not)

The page is one file with no libraries, served by GitHub Pages. Two things are packed into it here:

  - the typefaces (Khand 600, Hind 400 and 600; latin subset; SIL Open Font License 1.1), so the page
    asks no other server for anything but the forecast;
  - a saved copy of three real answers of the service (page/saved_answers.json). The page shows it
    only when the service cannot be reached and the reader asks for it, and always marks it as saved;
  - the served stations, from models/live.json, the default one (Pashan) first, each with the number of
    tiers of its model. With more than one station the page shows a plain drop-down to choose the station
    (docs/decisions.md, 2026-12-18 (15) and 2026-12-23 (2)).

Edit page/template.html and build. Never edit docs/index.html by hand: tests/test_page.py fails when
the built page and its sources disagree.
"""

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "page"
PAGE = ROOT / "docs" / "index.html"
FONTS = (("Khand", "khand", 600), ("Hind", "hind", 400), ("Hind", "hind", 600))


def font_faces():
    """The @font-face rules, with each font file inside the rule as base64."""
    rules = []
    for family, package, weight in FONTS:
        data = (SOURCES / "fonts" / f"{package}-latin-{weight}-normal.woff2").read_bytes()
        rules.append(f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weight};font-display:swap;"
                     f"src:url(data:font/woff2;base64,{base64.b64encode(data).decode()}) format('woff2')}}")
    return "\n".join(rules)


def saved_copy():
    """The three saved answers as the page expects them: one JSON object, one answer per line."""
    answers = json.loads((SOURCES / "saved_answers.json").read_text(encoding="utf-8"))
    health, stats, forecast = answers["health"], answers["stats"], answers["forecast"]

    def compact(answer):
        return json.dumps(answer, ensure_ascii=False, separators=(",", ":"))

    saved = ('{"saved_at":' + json.dumps(forecast["generated_at"]) + ',\n"health":' + compact(health) +
             ',\n"stats":' + compact(stats) + ',\n"forecast":' + compact(forecast) + "}")
    if "</script" in saved.lower():
        raise ValueError("a saved answer contains '</script', which would end the page's data block early")
    return saved


def stations():
    """The served stations as the page expects them: a JSON list of {sensor_id, name, tiers}, the default one
    first. `tiers` is how many tiers the station's model has. With one, the model has no smaller version to fall
    back on, and the page says why some hours have no forecast (docs/decisions.md, 2026-12-21 (5))."""
    from modelfile import DEFAULT_MODEL, live_models, load_model, tiers_of
    from aqi.rule_s.station_hours import STATIONS
    default = load_model(DEFAULT_MODEL)["sensor_id"]
    names = {default: "Pashan", **STATIONS}
    serve = live_models()["serve"]
    order = sorted(serve, key=lambda sensor: sensor != default)                    # the default first, then as listed
    return json.dumps([{"sensor_id": sensor, "name": names.get(sensor, str(sensor)),
                        "tiers": len(tiers_of(load_model(serve[sensor])))} for sensor in order], ensure_ascii=False)


def render():
    """The whole page as text: the template with the fonts, the saved copy and the served stations put in."""
    page = (SOURCES / "template.html").read_text(encoding="utf-8")
    for mark, value in (("/*FONTS*/", font_faces()), ("/*SAVED*/", saved_copy()), ("/*STATIONS*/", stations())):
        if page.count(mark) != 1:
            raise ValueError(f"page/template.html must contain {mark} exactly once, found {page.count(mark)}")
        page = page.replace(mark, value)
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build docs/index.html from page/.")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if the page is out of date")
    parser.add_argument("--out", type=Path, default=PAGE, help="where the page is (default: docs/index.html)")
    args = parser.parse_args(argv)

    built = render().encode("utf-8")
    if args.check:
        same = args.out.exists() and args.out.read_bytes() == built
        print(f"{args.out}: " + ("up to date with page/" if same else "NOT what page/ builds. Run: python build_page.py"))
        return 0 if same else 1
    args.out.write_bytes(built)
    print(f"written: {args.out}  ({len(built):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
