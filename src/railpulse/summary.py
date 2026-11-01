"""Summarize a loaded GTFS feed: core table sizes, file inventory and caveats."""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

from railpulse.data_loader import REQUIRED_TABLES, GTFSFeed

RAW_COUNTS_NOTE = (
    "Counts are raw row counts. RailPulse does not yet validate columns or "
    "references between tables."
)
NO_SERVICE_DATE_NOTE = (
    "No service date is selected, so the counts include trips from every "
    "service calendar in the feed."
)
FREQUENCIES_NOTE = (
    "frequencies.txt is present. Frequency-based trips are counted once, as "
    "listed in trips.txt; their repeated departures are not expanded or modeled."
)

_LINE_WIDTH = 78


@dataclass(frozen=True)
class FeedSummary:
    """Headline facts about a feed, ready to print or to check in tests.

    Attributes:
        source: Path the feed was loaded from.
        source_kind: ``"zip"`` or ``"directory"``.
        row_counts: Rows per core file, such as ``{"stops.txt": 5, ...}``,
            in the order of :data:`~railpulse.data_loader.REQUIRED_TABLES`.
        other_files: ``.txt`` files present in the feed but not loaded.
        notes: Caveats that apply to the numbers.
    """

    source: str
    source_kind: str
    row_counts: dict[str, int]
    other_files: tuple[str, ...]
    notes: tuple[str, ...]


def summarize_feed(feed: GTFSFeed) -> FeedSummary:
    """Count the rows of each core table and collect caveats for the reader."""
    row_counts = {f"{table}.txt": len(feed.tables[table]) for table in REQUIRED_TABLES}
    other_files = tuple(name for name in feed.file_names if name not in row_counts)

    notes = [RAW_COUNTS_NOTE, NO_SERVICE_DATE_NOTE]
    if "frequencies.txt" in feed.file_names:
        notes.append(FREQUENCIES_NOTE)

    return FeedSummary(
        source=str(feed.source),
        source_kind=feed.source_kind,
        row_counts=row_counts,
        other_files=other_files,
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

    lines += ["", "Notes"]
    for note in summary.notes:
        lines += textwrap.wrap(note, _LINE_WIDTH, initial_indent="  - ", subsequent_indent="    ")
    return "\n".join(lines)
