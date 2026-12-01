"""Check that a loaded GTFS feed is consistent enough to analyze.

:func:`validate_feed` runs every check and returns a :class:`ValidationReport`
instead of stopping at the first problem, so all of a feed's problems can be
fixed in one pass. Each issue is either an *error*, which makes later analysis
unsafe, or a *warning*, which is worth knowing about but doesn't make the feed
unusable. :meth:`ValidationReport.raise_for_errors` turns errors into a
:class:`~railpulse.errors.FeedValidationError` for code that must not continue.

Most rules come from the GTFS Schedule reference
(https://gtfs.org/documentation/schedule/reference/). Two are RailPulse's own,
because the network and delay models depend on them: every stop time must
name a ``stop_id``, and times must not go backwards along a trip. Both are
explained in ``docs/assumptions.md``.

Row numbers in issues count data rows from 1, starting after the header row.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from railpulse.data_loader import GTFSFeed
from railpulse.errors import FeedValidationError, InvalidTimeError
from railpulse.time_utils import parse_gtfs_time, parse_gtfs_times

Severity = Literal["error", "warning"]

#: Columns each core table must have. These are the columns the GTFS reference
#: always requires, plus ``stop_times.stop_id``, ``arrival_time`` and
#: ``departure_time``, which it requires only in some cases but RailPulse needs.
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "stops": ("stop_id",),
    "routes": ("route_id", "route_type"),
    "trips": ("route_id", "service_id", "trip_id"),
    "stop_times": ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"),
}

#: Identifier columns whose values must be unique within their table.
UNIQUE_COLUMNS: dict[str, str] = {"stops": "stop_id", "routes": "route_id", "trips": "trip_id"}

#: References between tables, as (table, column, referenced table, referenced
#: column). An optional column such as ``parent_station`` is checked only when
#: the feed has it.
REFERENCES: tuple[tuple[str, str, str, str], ...] = (
    ("trips", "route_id", "routes", "route_id"),
    ("stop_times", "trip_id", "trips", "trip_id"),
    ("stop_times", "stop_id", "stops", "stop_id"),
    ("stops", "parent_station", "stops", "stop_id"),
)

#: How many row numbers an issue keeps as examples.
MAX_EXAMPLE_ROWS = 5

_MAX_EXAMPLE_VALUES = 3
_FLEX_COLUMNS = ("location_id", "location_group_id")
_FLEX_NOTE = (
    " RailPulse needs a stop_id on every stop time; GTFS-Flex locations "
    "(location_id, location_group_id) are not supported."
)


@dataclass(frozen=True)
class ValidationIssue:
    """One problem found in a feed.

    Attributes:
        severity: ``"error"`` or ``"warning"``.
        code: A short, stable identifier such as ``"unknown_reference"``,
            for tests and scripts.
        file_name: The file the problem is in, such as ``"stop_times.txt"``.
        message: A sentence describing the problem.
        count: How many rows are affected, or 0 for a problem with the file
            itself, such as a missing column.
        rows: Numbers of up to :data:`MAX_EXAMPLE_ROWS` affected rows, where
            row 1 is the first row after the header.
    """

    severity: Severity
    code: str
    file_name: str
    message: str
    count: int = 0
    rows: tuple[int, ...] = ()


@dataclass(frozen=True)
class ValidationReport:
    """Every issue found in one feed, errors first in the order they were checked.

    Attributes:
        source: Path the feed was loaded from.
        issues: All issues, errors before warnings.
    """

    source: str
    issues: tuple[ValidationIssue, ...]

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def has_errors(self) -> bool:
        return any(issue.severity == "error" for issue in self.issues)

    def raise_for_errors(self) -> None:
        """Raise FeedValidationError if the report contains any error."""
        errors = self.errors
        if errors:
            first = errors[0]
            raise FeedValidationError(
                f"GTFS feed {self.source} failed validation with {_count(len(errors), 'error')}. "
                f"First: {first.file_name}: {first.message}",
                self,
            )


def validate_feed(feed: GTFSFeed) -> ValidationReport:
    """Check columns, identifiers, references, stop sequences and times.

    Checks that need a missing column are skipped; the missing column is
    reported instead.
    """
    tables = {name: feed.tables[name].reset_index(drop=True) for name in REQUIRED_COLUMNS}
    issues: list[ValidationIssue] = []

    for name, table in tables.items():
        _check_required_columns(name, table, issues)
    for name, table in tables.items():
        _check_identifiers(name, table, issues)
    _check_references(tables, issues)
    _check_stop_times(tables["stop_times"], issues)
    _check_unused_records(tables, issues)

    issues.sort(key=lambda issue: issue.severity != "error")  # stable: keeps check order
    return ValidationReport(str(feed.source), tuple(issues))


# --- Individual checks -------------------------------------------------------


def _check_required_columns(name: str, table: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    missing = [column for column in REQUIRED_COLUMNS[name] if column not in table.columns]
    if not missing:
        return
    message = f"Missing required column(s): {', '.join(missing)}."
    if name == "stop_times" and "stop_id" in missing and _has_flex_columns(table):
        message += _FLEX_NOTE
    issues.append(ValidationIssue("error", "missing_column", f"{name}.txt", message))


def _check_identifiers(name: str, table: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    file_name = f"{name}.txt"
    for column in REQUIRED_COLUMNS[name]:
        if column not in table.columns:
            continue
        if name == "stop_times" and column in ("arrival_time", "departure_time"):
            continue  # times may be blank at some stops; see _check_stop_times
        hint = _FLEX_NOTE if column == "stop_id" and _has_flex_columns(table) else ""
        _add_row_issue(
            issues, "error", "missing_value", file_name, table[column].isna(),
            lambda n, column=column, hint=hint: f"{_count(n, 'row')} {_has(n)} no {column}.{hint}",
        )

    column = UNIQUE_COLUMNS.get(name)
    if column in table.columns:
        values = table[column]
        duplicated = values.notna() & values.duplicated(keep=False)
        _add_row_issue(
            issues, "error", "duplicate_id", file_name, duplicated,
            lambda n: f"{_count(n, 'row')} share a {column} with another row "
            f"({_examples(values[duplicated])}).",
        )


def _check_references(tables: dict[str, pd.DataFrame], issues: list[ValidationIssue]) -> None:
    for name, column, target_name, target_column in REFERENCES:
        table, target = tables[name], tables[target_name]
        if column not in table.columns or target_column not in target.columns:
            continue
        values = table[column]
        unknown = values.notna() & ~values.isin(target[target_column].dropna())
        _add_row_issue(
            issues, "error", "unknown_reference", f"{name}.txt", unknown,
            lambda n, values=values, unknown=unknown, column=column, target_name=target_name: (
                f"{_count(n, 'row')} {'refers' if n == 1 else 'refer'} to a {column} that is "
                f"not in {target_name}.txt ({_examples(values[unknown])})."
            ),
        )


def _check_stop_times(stop_times: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    """Check stop sequences, time formats, required times and time order."""
    file_name = "stop_times.txt"
    columns = stop_times.columns

    sequence = None
    if "stop_sequence" in columns:
        raw = stop_times["stop_sequence"]
        valid = _matches(raw, r"[0-9]+")
        invalid = raw.notna() & ~valid
        _add_row_issue(
            issues, "error", "invalid_stop_sequence", file_name, invalid,
            lambda n: f"{_count(n, 'row')} {_has(n)} a stop_sequence that is not a "
            f"non-negative integer ({_examples(raw[invalid])}).",
        )
        sequence = pd.to_numeric(raw.where(valid)).astype("Int64")

    times = {}
    for column in ("arrival_time", "departure_time"):
        if column not in columns:
            continue
        raw = stop_times[column]
        times[column] = parse_gtfs_times(raw, errors="coerce")
        invalid = raw.notna() & times[column].isna()
        _add_row_issue(
            issues, "error", "invalid_time", file_name, invalid,
            lambda n, raw=raw, invalid=invalid, column=column: (
                f"{_count(n, 'row')} {_has(n)} an invalid {column}. "
                f"First: {_time_error(raw[invalid].iloc[0])}"
            ),
        )

    if sequence is None or "trip_id" not in columns or len(times) < 2:
        return  # the remaining checks need the order of stops and both times

    frame = pd.DataFrame(
        {
            "trip_id": stop_times["trip_id"],
            "sequence": sequence,
            "arrival_present": stop_times["arrival_time"].notna(),
            "departure_present": stop_times["departure_time"].notna(),
            "arrival": times["arrival_time"],
            "departure": times["departure_time"],
        }
    )
    if "timepoint" in columns:
        frame["timepoint"] = stop_times["timepoint"]
    frame = frame[frame["trip_id"].notna() & frame["sequence"].notna()]

    repeated = frame.duplicated(["trip_id", "sequence"], keep=False)
    _add_row_issue(
        issues, "error", "duplicate_stop_sequence", file_name, _full(stop_times, repeated),
        lambda n: f"{_count(n, 'row')} repeat a stop_sequence used by another row of the "
        f"same trip ({_examples(frame.loc[repeated, 'trip_id'], 'trip_id')}).",
    )
    # A trip with a repeated stop_sequence has no defined stop order, so the
    # order-dependent checks below skip it.
    frame = frame[~frame["trip_id"].isin(frame.loc[repeated, "trip_id"])]
    frame = frame.sort_values(["trip_id", "sequence"], kind="stable")

    trip = frame["trip_id"]
    end_stop = ~trip.duplicated(keep="first") | ~trip.duplicated(keep="last")
    missing_end = end_stop & ~frame["arrival_present"]
    _add_row_issue(
        issues, "error", "missing_time", file_name, _full(stop_times, missing_end),
        lambda n: f"{_count(n, 'row')} {_is(n)} the first or last stop of a trip but "
        f"{_has(n)} no arrival_time, which GTFS requires there.",
    )

    if "timepoint" in columns:
        exact = frame["timepoint"] == "1"
        missing_exact = exact & ~(frame["arrival_present"] & frame["departure_present"])
        _add_row_issue(
            issues, "error", "missing_time", file_name, _full(stop_times, missing_exact),
            lambda n: f"{_count(n, 'row')} {_has(n)} timepoint=1 (exact times) but no "
            f"arrival_time or departure_time.",
        )

    leaves_early = (frame["departure"] < frame["arrival"]).fillna(False)
    _add_row_issue(
        issues, "error", "decreasing_time", file_name, _full(stop_times, leaves_early),
        lambda n: f"{_count(n, 'row')} {_has(n)} a departure_time earlier than "
        f"{'its' if n == 1 else 'their'} arrival_time.",
    )

    # Compare each stop's first time with the last time known at an earlier stop
    # of the same trip. Stops without times are bridged rather than compared.
    time_in = frame["arrival"].fillna(frame["departure"])
    time_out = frame["departure"].fillna(frame["arrival"])
    previous_out = time_out.groupby(trip).shift().groupby(trip).ffill()
    goes_back = (time_in < previous_out).fillna(False)
    _add_row_issue(
        issues, "error", "decreasing_time", file_name, _full(stop_times, goes_back),
        lambda n: f"{_count(n, 'row')} {_has(n)} a time earlier than the departure from an "
        "earlier stop of the same trip. RailPulse needs times that don't go backwards "
        "along a trip.",
    )


def _check_unused_records(tables: dict[str, pd.DataFrame], issues: list[ValidationIssue]) -> None:
    """Warn about trips and routes that can't contribute to an analysis."""
    trips, routes, stop_times = tables["trips"], tables["routes"], tables["stop_times"]

    if "trip_id" in trips.columns and "trip_id" in stop_times.columns:
        trip_ids = trips["trip_id"]
        stops_per_trip = trip_ids.map(stop_times["trip_id"].value_counts()).fillna(0)
        _add_row_issue(
            issues, "warning", "trip_without_stop_times", "trips.txt",
            trip_ids.notna() & (stops_per_trip == 0),
            lambda n: f"{_count(n, 'trip')} {_has(n)} no rows in stop_times.txt.",
        )
        _add_row_issue(
            issues, "warning", "single_stop_trip", "trips.txt",
            trip_ids.notna() & (stops_per_trip == 1),
            lambda n: f"{_count(n, 'trip')} {_has(n)} only one stop time, so "
            f"{'it does' if n == 1 else 'they do'} not connect any stops.",
        )

    if "route_id" in routes.columns and "route_id" in trips.columns:
        route_ids = routes["route_id"]
        _add_row_issue(
            issues, "warning", "route_without_trips", "routes.txt",
            route_ids.notna() & ~route_ids.isin(trips["route_id"].dropna()),
            lambda n: f"{_count(n, 'route')} {_has(n)} no trips in trips.txt.",
        )


# --- Helpers ----------------------------------------------------------------


def _add_row_issue(
    issues: list[ValidationIssue],
    severity: Severity,
    code: str,
    file_name: str,
    mask: pd.Series,
    message: Callable[[int], str],
) -> None:
    """Record an issue for the rows where ``mask`` is true, if there are any."""
    positions = np.flatnonzero(mask.to_numpy(dtype=bool))
    if len(positions) == 0:
        return
    rows = tuple(int(position) + 1 for position in positions[:MAX_EXAMPLE_ROWS])
    issues.append(
        ValidationIssue(severity, code, file_name, message(len(positions)), len(positions), rows)
    )


def _full(table: pd.DataFrame, mask: pd.Series) -> pd.Series:
    """Expand a mask over some rows of ``table`` to all of its rows."""
    return mask.reindex(table.index, fill_value=False)


def _matches(values: pd.Series, pattern: str) -> pd.Series:
    """Whether each value matches ``pattern`` completely; missing values don't."""
    return values.astype(object).str.fullmatch(pattern, na=False).astype(bool)


def _has_flex_columns(table: pd.DataFrame) -> bool:
    return any(column in table.columns for column in _FLEX_COLUMNS)


def _time_error(value: str) -> str:
    try:
        parse_gtfs_time(value)
    except InvalidTimeError as exc:
        return str(exc)
    raise AssertionError(f"{value!r} was rejected by the column parser only")


def _examples(values: pd.Series, label: str = "for example") -> str:
    """Quote the first few distinct values, such as ``for example '9999', 'X1'``."""
    unique = list(dict.fromkeys(values))[:_MAX_EXAMPLE_VALUES]
    return f"{label} {', '.join(repr(str(value)) for value in unique)}"


def _count(n: int, noun: str) -> str:
    return f"{n:,} {noun}" if n == 1 else f"{n:,} {noun}s"


def _has(n: int) -> str:
    return "has" if n == 1 else "have"


def _is(n: int) -> str:
    return "is" if n == 1 else "are"
