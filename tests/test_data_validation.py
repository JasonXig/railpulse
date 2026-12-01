"""Tests for feed validation.

Each test starts from the valid synthetic sample feed and breaks one thing, so
a failure points at a single rule. Row numbers count data rows from 1.
"""

import pandas as pd
import pytest
from feed_edits import add_row, edit, with_tables

from railpulse.data_loader import load_feed
from railpulse.data_validation import (
    MAX_EXAMPLE_ROWS,
    REQUIRED_COLUMNS,
    ValidationReport,
    validate_feed,
)
from railpulse.errors import FeedValidationError, RailPulseError

# Positions (0-based) of some rows in the sample's stop_times.txt.
TRIP_101_FIRST, TRIP_101_SECOND, TRIP_101_THIRD, TRIP_101_LAST = 0, 1, 2, 3
TRIP_102_FIRST, TRIP_102_UNTIMED, TRIP_102_THIRD = 4, 5, 6
TRIP_201_FIRST = 12


@pytest.fixture
def feed(sample_feed_dir):
    return load_feed(sample_feed_dir)


def codes(report):
    return [issue.code for issue in report.issues]


def only_issue(report, code):
    matching = [issue for issue in report.issues if issue.code == code]
    assert len(matching) == 1, report.issues
    return matching[0]


class TestValidSampleFeed:
    def test_sample_feed_has_no_issues(self, feed):
        report = validate_feed(feed)
        assert report.issues == ()
        assert not report.has_errors

    def test_raise_for_errors_accepts_a_valid_feed(self, feed):
        validate_feed(feed).raise_for_errors()

    def test_validation_does_not_change_the_feed(self, feed):
        before = {name: table.copy() for name, table in feed.tables.items()}
        validate_feed(feed)
        for name, table in feed.tables.items():
            pd.testing.assert_frame_equal(table, before[name])


class TestRequiredColumns:
    @pytest.mark.parametrize(
        ("table", "column"),
        [(table, column) for table, columns in REQUIRED_COLUMNS.items() for column in columns],
    )
    def test_missing_required_column_is_reported(self, feed, table, column):
        broken = with_tables(feed, **{table: feed.tables[table].drop(columns=column)})
        issue = only_issue(validate_feed(broken), "missing_column")

        assert issue.severity == "error"
        assert issue.file_name == f"{table}.txt"
        assert column in issue.message
        assert issue.count == 0

    def test_all_missing_columns_of_a_table_are_named_together(self, feed):
        stop_times = feed.stop_times.drop(columns=["stop_id", "stop_sequence"])
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_column")
        assert "stop_id, stop_sequence" in issue.message

    def test_flex_locations_are_explained(self, feed):
        stop_times = feed.stop_times.drop(columns="stop_id").assign(location_id="zone-1")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_column")
        assert "GTFS-Flex" in issue.message


class TestIdentifiers:
    def test_missing_identifier_is_reported_with_its_row(self, feed):
        trips = edit(feed.trips, 1, route_id=None)
        report = validate_feed(with_tables(feed, trips=trips))

        issue = only_issue(report, "missing_value")
        assert issue.file_name == "trips.txt"
        assert issue.message == "1 row has no route_id."
        assert issue.rows == (2,)
        # A blank value is missing, not an unknown reference, so it is reported once.
        assert codes(report) == ["missing_value"]

    def test_duplicate_identifier_reports_every_copy(self, feed):
        stops = edit(feed.stops, 4, stop_id="0100")
        issue = only_issue(validate_feed(with_tables(feed, stops=stops)), "duplicate_id")

        assert issue.file_name == "stops.txt"
        assert issue.count == 2
        assert issue.rows == (1, 5)
        assert "'0100'" in issue.message

    def test_identifiers_are_compared_as_text(self, feed):
        # "100" is a different stop_id from "0100", even though both look like 100.
        stop_times = edit(feed.stop_times, TRIP_101_FIRST, stop_id="100")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "unknown_reference")
        assert "'100'" in issue.message


class TestReferences:
    @pytest.mark.parametrize(
        ("table", "position", "column", "target"),
        [
            ("trips", 0, "route_id", "routes.txt"),
            ("stop_times", TRIP_101_THIRD, "trip_id", "trips.txt"),
            ("stop_times", TRIP_101_THIRD, "stop_id", "stops.txt"),
        ],
    )
    def test_unknown_reference_is_reported(self, feed, table, position, column, target):
        broken = edit(feed.tables[table], position, **{column: "9999"})
        issue = only_issue(validate_feed(with_tables(feed, **{table: broken})), "unknown_reference")

        assert issue.severity == "error"
        assert issue.file_name == f"{table}.txt"
        assert issue.message == f"1 row refers to a {column} that is not in {target} (for example '9999')."
        assert issue.rows == (position + 1,)


class TestParentStation:
    def test_unknown_parent_station_is_reported(self, feed):
        stops = feed.stops.assign(parent_station=None)
        stops = edit(stops, 2, parent_station="S999")
        issue = only_issue(validate_feed(with_tables(feed, stops=stops)), "unknown_reference")

        assert issue.file_name == "stops.txt"
        assert issue.message == (
            "1 row refers to a parent_station that is not in stops.txt (for example 'S999')."
        )

    def test_parent_station_is_optional(self, feed):
        assert "parent_station" not in feed.stops.columns
        assert validate_feed(feed).issues == ()


class TestStopSequence:
    @pytest.mark.parametrize("value", ["-1", "1.0", "abc", " 2", "2 "])
    def test_non_integer_stop_sequence_is_reported(self, feed, value):
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, stop_sequence=value)
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "invalid_stop_sequence")
        assert issue.rows == (TRIP_101_SECOND + 1,)

    def test_missing_stop_sequence_is_reported(self, feed):
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, stop_sequence=None)
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_value")
        assert issue.message == "1 row has no stop_sequence."

    @pytest.mark.parametrize("value", ["1", "01"])
    def test_repeated_stop_sequence_in_a_trip_is_reported(self, feed, value):
        # The last stop (08:37) now shares stop_sequence 1 with the first stop.
        stop_times = edit(feed.stop_times, TRIP_101_LAST, stop_sequence=value)
        report = validate_feed(with_tables(feed, stop_times=stop_times))

        issue = only_issue(report, "duplicate_stop_sequence")
        assert issue.rows == (TRIP_101_FIRST + 1, TRIP_101_LAST + 1)
        assert "trip_id '101'" in issue.message
        # The trip has no defined stop order, so the time-order checks skip it
        # instead of guessing an order (one guess would put 08:37 before 08:10).
        assert codes(report) == ["duplicate_stop_sequence"]

    def test_same_stop_sequence_in_different_trips_is_fine(self, feed):
        # Every trip in the sample starts at stop_sequence 1 except trip 201.
        assert (feed.stop_times["stop_sequence"] == "1").sum() > 1
        assert validate_feed(feed).issues == ()

    def test_file_order_does_not_matter(self, feed):
        reversed_rows = feed.stop_times.iloc[::-1].reset_index(drop=True)
        assert validate_feed(with_tables(feed, stop_times=reversed_rows)).issues == ()


class TestTimes:
    def test_invalid_time_is_reported_with_the_reason(self, feed):
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, arrival_time="8:5:00")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "invalid_time")

        assert issue.rows == (TRIP_101_SECOND + 1,)
        assert "arrival_time" in issue.message
        assert "'8:5:00'" in issue.message
        assert "two digits" in issue.message

    # The sample marks these rows timepoint=1, which needs both times on its own,
    # so the tests below set timepoint=0 to check one rule at a time.

    @pytest.mark.parametrize("position", [TRIP_101_FIRST, TRIP_101_LAST])
    def test_first_and_last_stop_need_an_arrival_time(self, feed, position):
        stop_times = edit(feed.stop_times, position, arrival_time=None, timepoint="0")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_time")

        assert issue.rows == (position + 1,)
        assert "first or last stop" in issue.message

    def test_first_and_last_stop_are_found_by_stop_sequence(self, feed):
        # Trip 151's first stop by stop_sequence is its second row in the file.
        first_by_sequence = 9
        stop_times = edit(feed.stop_times, first_by_sequence, arrival_time=None, timepoint="0")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_time")
        assert issue.rows == (first_by_sequence + 1,)

    def test_first_stop_without_departure_time_is_allowed(self, feed):
        # GTFS requires arrival_time, but not departure_time, at the first stop.
        stop_times = edit(feed.stop_times, TRIP_101_FIRST, departure_time=None, timepoint="0")
        assert validate_feed(with_tables(feed, stop_times=stop_times)).issues == ()

    def test_blank_intermediate_times_are_allowed(self, feed):
        untimed = feed.stop_times.iloc[TRIP_102_UNTIMED]
        assert pd.isna(untimed["arrival_time"]) and untimed["timepoint"] == "0"
        assert validate_feed(feed).issues == ()

    def test_exact_timepoint_needs_both_times(self, feed):
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, departure_time=None)
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "missing_time")

        assert issue.rows == (TRIP_101_SECOND + 1,)
        assert "timepoint=1" in issue.message

    def test_departure_before_arrival_is_reported(self, feed):
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, departure_time="08:09:00")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "decreasing_time")

        assert issue.rows == (TRIP_101_SECOND + 1,)
        assert "earlier than its arrival_time" in issue.message

    def test_time_earlier_than_previous_stop_is_reported(self, feed):
        stop_times = edit(feed.stop_times, TRIP_101_THIRD, arrival_time="08:05:00")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "decreasing_time")

        assert issue.rows == (TRIP_101_THIRD + 1,)
        assert "earlier stop of the same trip" in issue.message

    def test_time_order_is_checked_across_untimed_stops(self, feed):
        # Trip 102 leaves its first stop at 09:00 and has no times at its second.
        stop_times = edit(feed.stop_times, TRIP_102_THIRD, arrival_time="08:59:00")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "decreasing_time")
        assert issue.rows == (TRIP_102_THIRD + 1,)

    def test_equal_times_are_allowed(self, feed):
        # The sample's first stops have arrival_time == departure_time.
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, arrival_time="08:00:00")
        assert validate_feed(with_tables(feed, stop_times=stop_times)).issues == ()

    def test_times_continue_past_midnight(self, feed):
        # 23:50 -> 24:58 is later, not earlier, because times count from the service day.
        stop_times = edit(
            feed.stop_times, TRIP_201_FIRST, arrival_time="23:50:00", departure_time="23:50:00"
        )
        assert validate_feed(with_tables(feed, stop_times=stop_times)).issues == ()


class TestWarnings:
    def test_trip_without_stop_times(self, feed):
        trips = add_row(feed.trips, route_id="01", service_id="WKDY", trip_id="199")
        report = validate_feed(with_tables(feed, trips=trips))

        issue = only_issue(report, "trip_without_stop_times")
        assert issue.severity == "warning"
        assert issue.rows == (len(trips),)
        assert not report.has_errors

    def test_trip_with_a_single_stop(self, feed):
        stop_times = feed.stop_times.drop(index=feed.stop_times.index[-1])
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "single_stop_trip")

        assert issue.file_name == "trips.txt"
        assert issue.message == "1 trip has only one stop time, so it does not connect any stops."

    def test_route_without_trips(self, feed):
        routes = add_row(feed.routes, route_id="04", agency_id="RPDEMO", route_type="2")
        issue = only_issue(validate_feed(with_tables(feed, routes=routes)), "route_without_trips")
        assert issue.severity == "warning"


class TestReport:
    def test_every_problem_is_reported_in_one_pass(self, feed):
        stops = edit(feed.stops, 4, stop_id="0100")
        stop_times = edit(feed.stop_times, TRIP_101_SECOND, arrival_time="8:5:00", stop_id="9999")
        routes = add_row(feed.routes, route_id="04", route_type="2")
        report = validate_feed(with_tables(feed, stops=stops, stop_times=stop_times, routes=routes))

        assert codes(report) == [
            "duplicate_id",
            "unknown_reference",
            "invalid_time",
            "route_without_trips",
        ]

    def test_errors_come_before_warnings(self, feed):
        routes = add_row(feed.routes, route_id="04", route_type="2")
        trips = edit(feed.trips, 0, service_id=None)
        report = validate_feed(with_tables(feed, routes=routes, trips=trips))

        assert [issue.severity for issue in report.issues] == ["error", "warning"]
        assert report.errors == report.issues[:1]
        assert report.warnings == report.issues[1:]

    def test_example_rows_are_limited_but_the_count_is_not(self, feed):
        stop_times = feed.stop_times.assign(stop_id="9999")
        issue = only_issue(validate_feed(with_tables(feed, stop_times=stop_times)), "unknown_reference")

        assert issue.count == len(stop_times)
        assert issue.rows == tuple(range(1, MAX_EXAMPLE_ROWS + 1))
        assert issue.message.startswith(f"{len(stop_times)} rows refer")

    def test_raise_for_errors(self, feed):
        trips = edit(feed.trips, 0, service_id=None)
        report = validate_feed(with_tables(feed, trips=trips))

        with pytest.raises(FeedValidationError) as excinfo:
            report.raise_for_errors()
        assert isinstance(excinfo.value, RailPulseError)
        assert excinfo.value.report is report
        assert "1 error" in str(excinfo.value)
        assert "trips.txt: 1 row has no service_id." in str(excinfo.value)

    def test_warnings_alone_do_not_raise(self):
        report = ValidationReport(source="feed", issues=())
        report.raise_for_errors()
