"""Parse and format GTFS Schedule times as service-day seconds.

A GTFS time such as ``25:10:00`` is not a clock reading. It is the time since
the start of the trip's service day, measured from "noon minus 12h" (midnight,
except on days when daylight saving time changes). A train that belongs to
Monday's timetable but runs at 01:10 on Tuesday is therefore written
``25:10:00``. RailPulse keeps such values as integer seconds since the start of
the service day. It does not convert them to ``datetime`` objects, which can't
represent hours of 24 or more and would need a date the feed doesn't give.

GTFS reference: https://gtfs.org/documentation/schedule/reference/#field-types
"""

from __future__ import annotations

import operator
import re
from typing import Literal

import pandas as pd

from railpulse.errors import InvalidTimeError

#: Largest time RailPulse accepts (99:59:59): GTFS hours have at most two digits.
MAX_GTFS_TIME_SECONDS = 99 * 3600 + 59 * 60 + 59

# Hours have one or two digits (GTFS accepts H:MM:SS as well as HH:MM:SS).
# Minutes and seconds have exactly two digits and stay below 60. [0-9] is used
# instead of \d, which would also match non-ASCII digits such as Arabic-Indic ones.
_TIME_PATTERN = r"([0-9]{1,2}):([0-5][0-9]):([0-5][0-9])"
_TIME_RE = re.compile(_TIME_PATTERN)
_EXPECTED = "Expected HH:MM:SS or H:MM:SS, for example 08:05:00 or 25:10:00"


def parse_gtfs_time(value: str) -> int:
    """Convert a GTFS time to seconds since the start of the service day.

    >>> parse_gtfs_time("08:05:00")
    29100
    >>> parse_gtfs_time("25:10:00")
    90600

    Raises:
        TypeError: If ``value`` isn't a string. A missing time (an empty CSV
            field) is a missing value in a loaded table and has to be handled
            by the caller, because whether it is allowed depends on the stop.
        InvalidTimeError: If ``value`` isn't a valid GTFS time.
    """
    if not isinstance(value, str):
        raise TypeError(f"GTFS time must be a string, not {type(value).__name__}: {value!r}")
    match = _TIME_RE.fullmatch(value)
    if match is None:
        raise InvalidTimeError(f"Invalid GTFS time {value!r}: {_diagnose(value)}. {_EXPECTED}.")
    hours, minutes, seconds = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def format_gtfs_time(seconds: int) -> str:
    """Write seconds since the start of the service day as a GTFS time.

    Hours always have two digits, so the result can differ from the text it was
    parsed from: ``format_gtfs_time(parse_gtfs_time("8:00:00"))`` is
    ``"08:00:00"``.

    >>> format_gtfs_time(90600)
    '25:10:00'

    Raises:
        TypeError: If ``seconds`` isn't an integer. ``bool`` is rejected too.
        InvalidTimeError: If ``seconds`` is negative or greater than
            :data:`MAX_GTFS_TIME_SECONDS`.
    """
    if isinstance(seconds, bool):
        raise TypeError("GTFS time seconds must be an integer, not bool")
    try:
        total = operator.index(seconds)
    except TypeError:
        raise TypeError(
            f"GTFS time seconds must be an integer, not {type(seconds).__name__}: {seconds!r}"
        ) from None
    if not 0 <= total <= MAX_GTFS_TIME_SECONDS:
        raise InvalidTimeError(
            f"{total} seconds can't be written as a GTFS time; it must be between 0 "
            f"and {MAX_GTFS_TIME_SECONDS} (99:59:59)."
        )
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def parse_gtfs_times(
    values: pd.Series, *, errors: Literal["raise", "coerce"] = "raise"
) -> pd.Series:
    """Parse a whole column of GTFS times, such as ``stop_times["arrival_time"]``.

    The column is processed in one vectorized step, which matters for feeds
    with millions of stop times. The rules are the same as for
    :func:`parse_gtfs_time`. Missing values stay missing.

    Args:
        values: Strings and missing values, as produced by the loader.
        errors: With ``"raise"``, the first invalid value raises
            :class:`~railpulse.errors.InvalidTimeError`. With ``"coerce"``,
            invalid values become missing; compare the result with
            ``values.notna()`` to find them.

    Returns:
        Seconds as a nullable integer (``Int64``) Series with the same index
        and name as ``values``.
    """
    if errors not in ("raise", "coerce"):
        raise ValueError(f"errors must be 'raise' or 'coerce', not {errors!r}")

    parts = values.astype(object).str.extract(rf"\A{_TIME_PATTERN}\Z")
    hours, minutes, seconds = (pd.to_numeric(parts[i]).astype("Int64") for i in range(3))
    result = (hours * 3600 + minutes * 60 + seconds).rename(values.name)

    invalid = values.notna() & result.isna()
    if errors == "raise" and invalid.any():
        first = values[invalid].iloc[0]
        parse_gtfs_time(first)  # raises, with a message that explains the problem
        raise AssertionError(f"{first!r} was rejected by the column parser only")
    return result


def _diagnose(value: str) -> str:
    """Explain why ``value`` doesn't match the GTFS time format."""
    if value == "":
        return "the value is empty"
    if value != value.strip():
        return "remove the spaces or other whitespace around it"
    if value.startswith("-"):
        return "negative times are not allowed"
    parts = value.split(":")
    if len(parts) != 3:
        return "it must have three parts separated by colons"
    if not all(part.isascii() and part.isdigit() for part in parts):
        return "hours, minutes and seconds must be written with the digits 0-9"
    hours, minutes, seconds = parts
    if len(hours) > 2:
        return "hours can have at most two digits"
    if len(minutes) != 2 or len(seconds) != 2:
        return "minutes and seconds must have exactly two digits"
    if int(minutes) > 59:
        return "minutes must be between 00 and 59"
    if int(seconds) > 59:
        return "seconds must be between 00 and 59"
    return "it isn't in the expected format"
