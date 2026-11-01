"""Tests for railpulse.summary: feed counts, caveats and text formatting."""

from __future__ import annotations

import re

from railpulse.data_loader import load_feed
from railpulse.summary import (
    FREQUENCIES_NOTE,
    NO_SERVICE_DATE_NOTE,
    RAW_COUNTS_NOTE,
    FeedSummary,
    format_summary,
    summarize_feed,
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


def test_always_states_the_caveats(sample_feed_dir):
    summary = summarize_feed(load_feed(sample_feed_dir))

    assert summary.notes == (RAW_COUNTS_NOTE, NO_SERVICE_DATE_NOTE)


def test_flags_frequency_based_service(feed_copy):
    (feed_copy / "frequencies.txt").write_text(
        "trip_id,start_time,end_time,headway_secs\n301,06:00:00,10:00:00,1800\n",
        encoding="utf-8",
    )
    summary = summarize_feed(load_feed(feed_copy))

    assert summary.notes[-1] == FREQUENCIES_NOTE
    assert "frequencies.txt" in summary.other_files


def test_header_only_table_counts_zero_rows(feed_copy):
    (feed_copy / "stop_times.txt").write_text(
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n", encoding="utf-8"
    )

    assert summarize_feed(load_feed(feed_copy)).row_counts["stop_times.txt"] == 0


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
        notes=(),
    )
    lines = format_summary(summary).splitlines()

    count_lines = [line for line in lines if line.startswith("  ") and line.strip()]
    assert [line.split()[-1] for line in count_lines] == ["Rows", "1,234", "5", "67,890", "1,234,567"]
    assert len({len(line) for line in count_lines}) == 1  # right-aligned column
    assert "Other .txt files (not loaded): none" in lines
