"""Tests for railpulse.summary: feed counts, caveats and text formatting."""

from __future__ import annotations

import re

from railpulse.data_loader import load_feed
from railpulse.data_validation import ValidationIssue, ValidationReport
from railpulse.summary import (
    FREQUENCIES_NOTE,
    NO_SERVICE_DATE_NOTE,
    ROWS_NOTE,
    FeedSummary,
    format_summary,
    summarize_feed,
)

NO_PROBLEMS = ValidationReport(source="feed.zip", issues=())


def break_stop_reference(feed_dir):
    """Point the third stop of trip 101 (row 3 of stop_times.txt) at an unknown stop."""
    path = feed_dir / "stop_times.txt"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("101,08:23:00,08:24:00,0300,3,1", "101,08:23:00,08:24:00,9999,3,1"),
        encoding="utf-8",
    )


def test_counts_rows_of_the_core_tables_in_order(sample_feed_dir):
    summary = summarize_feed(load_feed(sample_feed_dir))

    assert list(summary.row_counts.items()) == [
        ("stops.txt", 5),
        ("routes.txt", 3),
        ("trips.txt", 6),
        ("stop_times.txt", 19),
    ]


def test_records_where_the_feed_came_from(sample_feed_dir, make_zip):
    archive = make_zip(sample_feed_dir)
    summary = summarize_feed(load_feed(archive))

    assert summary.source == str(archive)
    assert summary.source_kind == "zip"


def test_lists_the_other_files_without_loading_them(sample_feed_dir):
    summary = summarize_feed(load_feed(sample_feed_dir))

    assert summary.other_files == ("agency.txt", "calendar.txt", "feed_info.txt")


def test_always_states_the_service_date_caveat(sample_feed_dir):
    summary = summarize_feed(load_feed(sample_feed_dir))

    assert summary.notes == (NO_SERVICE_DATE_NOTE,)


def test_validates_the_feed(sample_feed_dir):
    summary = summarize_feed(load_feed(sample_feed_dir))
    text = format_summary(summary)

    assert summary.validation.issues == ()
    assert "Validation: no problems found (checked required columns," in text


def test_reports_validation_problems_with_row_numbers(feed_copy):
    break_stop_reference(feed_copy)
    summary = summarize_feed(load_feed(feed_copy))
    text = format_summary(summary)

    assert summary.validation.has_errors
    assert summary.notes[0] == ROWS_NOTE
    assert "Validation: 1 error, 0 warnings" in text
    assert "  - ERROR stop_times.txt: 1 row refers to a stop_id that is not in" in text
    assert "(for example '9999'). Row 3." in " ".join(text.split())


def test_flags_frequency_based_service(feed_copy):
    (feed_copy / "frequencies.txt").write_text(
        "trip_id,start_time,end_time,headway_secs\n301,06:00:00,10:00:00,1800\n",
        encoding="utf-8",
    )
    summary = summarize_feed(load_feed(feed_copy))

    assert summary.notes[-1] == FREQUENCIES_NOTE
    assert list(summary.row_counts)[-1] == "frequencies.txt"
    assert summary.row_counts["frequencies.txt"] == 1
    assert "frequencies.txt" not in summary.other_files


def test_header_only_frequencies_file_is_not_flagged(feed_copy):
    # Some publishers include frequencies.txt with a header and no rows.
    (feed_copy / "frequencies.txt").write_text(
        "trip_id,start_time,end_time,headway_secs,exact_times\n", encoding="utf-8"
    )
    summary = summarize_feed(load_feed(feed_copy))

    assert summary.row_counts["frequencies.txt"] == 0
    assert FREQUENCIES_NOTE not in summary.notes


def test_header_only_table_counts_zero_rows(feed_copy):
    (feed_copy / "stop_times.txt").write_text(
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n", encoding="utf-8"
    )

    summary = summarize_feed(load_feed(feed_copy))

    assert summary.row_counts["stop_times.txt"] == 0
    assert {issue.code for issue in summary.validation.warnings} == {"trip_without_stop_times"}


def test_text_report_shows_each_count(sample_feed_dir):
    text = format_summary(summarize_feed(load_feed(sample_feed_dir)))

    assert text.splitlines()[0] == "RailPulse feed summary"
    for name, rows in [("stops", 5), ("routes", 3), ("trips", 6), ("stop_times", 19)]:
        assert re.search(rf"^  {name}\.txt +{rows}$", text, re.MULTILINE), name
    assert "Other .txt files (not loaded): agency.txt, calendar.txt, feed_info.txt" in text
    assert "No service date is selected" in text


def test_text_report_aligns_large_counts_with_separators():
    summary = FeedSummary(
        source="feed.zip",
        source_kind="zip",
        row_counts={"stops.txt": 1234, "routes.txt": 5, "trips.txt": 67890, "stop_times.txt": 1234567},
        other_files=(),
        validation=NO_PROBLEMS,
        notes=(),
    )
    lines = format_summary(summary).splitlines()

    table_start = lines.index("") + 1  # the table follows the first blank line
    count_lines = lines[table_start : lines.index("", table_start)]
    assert [line.split()[-1] for line in count_lines] == ["Rows", "1,234", "5", "67,890", "1,234,567"]
    assert len({len(line) for line in count_lines}) == 1  # right-aligned column
    assert "Other .txt files (not loaded): none" in lines


def test_text_report_says_how_many_rows_are_not_listed():
    issue = ValidationIssue(
        "error", "unknown_reference", "stop_times.txt", "12 rows refer to a stop_id.", 12,
        (1, 2, 3, 4, 5),
    )
    summary = FeedSummary(
        source="feed.zip",
        source_kind="zip",
        row_counts={"stops.txt": 0, "routes.txt": 0, "trips.txt": 0, "stop_times.txt": 12},
        other_files=(),
        validation=ValidationReport(source="feed.zip", issues=(issue,)),
        notes=(),
    )
    unwrapped = " ".join(format_summary(summary).split())
    assert "Rows 1, 2, 3, 4, 5 and 7 more." in unwrapped
