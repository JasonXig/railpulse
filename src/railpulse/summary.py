"""Summarize a loaded GTFS feed: table sizes, validation results and caveats."""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

from railpulse.data_loader import OPTIONAL_TABLES, REQUIRED_TABLES, GTFSFeed
from railpulse.data_validation import ValidationIssue, ValidationReport, validate_feed

CHECKS_DESCRIPTION = "required columns, identifiers, references, stop_sequence and times"
ROWS_NOTE = (
    "Row numbers count data rows from 1, starting after the header row. The "
    "row counts above include rows with problems."
)
NO_SERVICE_DATE_NOTE = (
    "No service date is selected, so the counts include trips from every "
    "service calendar in the feed."
)
FREQUENCIES_NOTE = (
    "frequencies.txt defines frequency-based service. Those trips are counted "
    "once, as listed in trips.txt; their repeated departures are not expanded "
    "or modeled."
)

_LINE_WIDTH = 78


@dataclass(frozen=True)
class FeedSummary:
    """Headline facts about a feed, ready to print or to check in tests.

    Attributes:
        source: Path the feed was loaded from.
        source_kind: ``"zip"`` or ``"directory"``.
        row_counts: Rows per loaded file, such as ``{"stops.txt": 5, ...}``:
            the core files in the order of
            :data:`~railpulse.data_loader.REQUIRED_TABLES`, then any loaded
            optional file, such as ``frequencies.txt``.
        other_files: ``.txt`` files present in the feed but not loaded.
        validation: Result of :func:`~railpulse.data_validation.validate_feed`.
        notes: Caveats that apply to the numbers.
    """

    source: str
    source_kind: str
    row_counts: dict[str, int]
    other_files: tuple[str, ...]
    validation: ValidationReport
    notes: tuple[str, ...]


def summarize_feed(feed: GTFSFeed) -> FeedSummary:
    """Count and validate the core tables and collect caveats for the reader."""
    loaded = [*REQUIRED_TABLES, *(table for table in OPTIONAL_TABLES if table in feed.tables)]
    row_counts = {f"{table}.txt": len(feed.tables[table]) for table in loaded}
    other_files = tuple(name for name in feed.file_names if name not in row_counts)
    validation = validate_feed(feed)

    notes = [ROWS_NOTE] if validation.issues else []
    notes.append(NO_SERVICE_DATE_NOTE)
    # A header-only frequencies.txt, which some publishers include, defines nothing.
    if row_counts.get("frequencies.txt", 0) > 0:
        notes.append(FREQUENCIES_NOTE)

    return FeedSummary(
        source=str(feed.source),
        source_kind=feed.source_kind,
        row_counts=row_counts,
        other_files=other_files,
        validation=validation,
        notes=tuple(notes),
    )


def format_summary(summary: FeedSummary) -> str:
    """Render a summary as plain text for the terminal."""
    counts = {name: f"{rows:,}" for name, rows in summary.row_counts.items()}
    name_width = max(len("File"), *(len(name) for name in counts))
    rows_width = max(len("Rows"), *(len(rows) for rows in counts.values()))

    lines = [
        "RailPulse feed summary",
        f"Feed: {summary.source} ({summary.source_kind})",
        "",
        f"  {'File':<{name_width}}  {'Rows':>{rows_width}}",
    ]
    lines += [f"  {name:<{name_width}}  {rows:>{rows_width}}" for name, rows in counts.items()]

    other = ", ".join(summary.other_files) if summary.other_files else "none"
    lines.append("")
    lines += textwrap.wrap(
        f"Other .txt files (not loaded): {other}", _LINE_WIDTH, subsequent_indent="  "
    )

    lines.append("")
    lines += _format_validation(summary.validation)

    lines += ["", "Notes"]
    for note in summary.notes:
        lines += _bullet(note)
    return "\n".join(lines)


def _format_validation(report: ValidationReport) -> list[str]:
    if not report.issues:
        return textwrap.wrap(
            f"Validation: no problems found (checked {CHECKS_DESCRIPTION}).",
            _LINE_WIDTH,
            subsequent_indent="  ",
        )
    errors, warnings = len(report.errors), len(report.warnings)
    lines = [
        f"Validation: {errors} error{'' if errors == 1 else 's'}, "
        f"{warnings} warning{'' if warnings == 1 else 's'}"
    ]
    for issue in report.issues:
        lines += _bullet(
            f"{issue.severity.upper()} {issue.file_name}: {issue.message}{_rows_text(issue)}"
        )
    return lines


def _rows_text(issue: ValidationIssue) -> str:
    if not issue.rows:
        return ""
    label = "Row" if issue.count == 1 else "Rows"
    text = f" {label} {', '.join(str(row) for row in issue.rows)}"
    hidden = issue.count - len(issue.rows)
    return f"{text} and {hidden:,} more." if hidden else f"{text}."


def _bullet(text: str) -> list[str]:
    return textwrap.wrap(text, _LINE_WIDTH, initial_indent="  - ", subsequent_indent="    ")
