"""The weather a model reads in the hourly job, asked and turned into columns by the code that built the archive.

    table = ask(spec["weather"], today)             # one request per station and run
    extra = columns(rows, table, spec["weather"])   # the 16 columns, exactly as in training

The model file's "weather" section (fit_model.weather_section) says where to ask and which field. Both the
target hour and the row's own hour come from that field, previous_day1 or previous_day2, never from the latest
forecast. In a late run, after an outage or when a reading arrives hours late, the latest forecast can come from
a weather run that started less than 24 hours before the target hour: fresher than anything the model learned
from (docs/decisions.md, 2026-12-18 (15)). At the normal hour the two are the same.

The request is weather.ask(), the one that built the archive: both fields, every variable, hours in UTC, here
from yesterday to the day after tomorrow. weather.hours_of() checks the answer and weather.lookup() makes the
columns. Nothing is filled in: an hour the answer does not have stays empty, and that row is not issued.
"""

import time
from datetime import timedelta

import requests

import weather

TRIES, WAIT = 3, 30        # one try and two more, 30 seconds apart (2026-12-18 (15))


class NoWeather(Exception):
    """Open-Meteo gave no usable answer after every try. The station issues nothing in this run."""


def window(today):
    """(first day, last day) to ask for: yesterday holds the oldest own hours, the day after tomorrow the last targets."""
    return today - timedelta(days=1), today + timedelta(days=2)


def field_of(section):
    """1 or 2: the field both hours are read from. A model file that wants anything else is refused."""
    if not section["target_hour"] == section["own_hour"] == section["field"]:
        raise ValueError(f"both hours must come from the model's field, not {section['target_hour']!r}")
    if section["model"] != weather.MODEL:
        raise ValueError(f"the model file wants {section['model']}, the archive is {weather.MODEL}")
    return int(section["field"].removeprefix("previous_day"))


def ask(section, today, sleep=time.sleep):
    """The answer for the section's place, as a table like the archive's. Tried three times, 30 s apart."""
    field_of(section)
    start, end = window(today)
    place = (section["latitude"], section["longitude"])
    for attempt in range(1, TRIES + 1):
        try:
            return weather.hours_of(weather.ask(start, end, place), start, end)
        except (requests.RequestException, ValueError, KeyError) as problem:
            if attempt == TRIES:
                raise NoWeather(f"no usable answer from Open-Meteo after {TRIES} tries "
                                f"({type(problem).__name__})") from problem
            sleep(WAIT)


def columns(rows, table, section):
    """The 16 weather columns for the origin rows `rows`, by weather.lookup(), the training's code. An hour the
    table does not have stays empty."""
    return weather.lookup(rows, table, field_of(section))
