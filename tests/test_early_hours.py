"""Tests for the count of hours that were saved too early.

    pytest tests/test_early_hours.py -v

Made-up hours, no database and no internet.
"""

import pandas as pd
import pytest

from aqi.explore.early_hours import HOUR, compare, counts, touched

START = pd.Timestamp("2026-11-01 00:30", tz="UTC")


def hours(n):
    return pd.date_range(START, periods=n, freq="h")


def test_only_hours_on_both_sides_are_compared_and_rounding_is_not_a_difference():
    ours = pd.DataFrame({"stored": [10.0, 20.0, 30.0], "saved_at": hours(3) + 2.5 * HOUR}, index=hours(3))
    theirs = pd.DataFrame({"now": [10.04, 26.0], "quarters": [4, 4]}, index=hours(2))
    both = compare(ours, theirs)
    assert list(both["differs"]) == [False, True]
    assert both["diff"].iloc[1] == -6.0
    assert list(both["age_h"]) == [2.5, 2.5]


def test_the_average_difference_is_over_the_hours_that_differ():
    both = pd.DataFrame({"diff": [0.0, 0.0, 2.0, -6.0], "differs": [False, False, True, True]})
    c = counts(both)
    assert (c["hours"], c["differ"], c["share"]) == (4, 2, 0.5)
    assert (c["mean_abs"], c["max_abs"], c["mean_signed"], c["over_5"]) == (4.0, 6.0, -2.0, 1)


@pytest.mark.parametrize("offset, column", [(24, "y"), (0, "value"), (-168, "a lag"), (-3, "a lag")])
def test_a_row_is_touched_where_it_uses_the_hour(offset, column):
    row = pd.DatetimeIndex([START + 500 * HOUR])
    marks = touched(row, [row[0] + offset * HOUR]).iloc[0]
    assert marks[column] and marks["any column"]
    assert marks[["y", "value", "a lag"]].sum() == 1


def test_the_rolling_mean_reaches_back_167_hours_and_no_further():
    row = pd.DatetimeIndex([START + 500 * HOUR])
    inside, outside = touched(row, [row[0] - 167 * HOUR]).iloc[0], touched(row, [row[0] - 169 * HOUR]).iloc[0]
    assert inside["any column"] and not inside["a lag"]
    assert not outside["any column"]
