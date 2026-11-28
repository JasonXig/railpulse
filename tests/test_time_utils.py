"""Tests for GTFS time parsing and formatting."""

import numpy as np
import pandas as pd
import pytest

from railpulse.data_loader import load_feed
from railpulse.errors import InvalidTimeError, RailPulseError
from railpulse.time_utils import (
    MAX_GTFS_TIME_SECONDS,
    format_gtfs_time,
    parse_gtfs_time,
    parse_gtfs_times,
)

VALID_TIMES = [
    ("08:05:00", 8 * 3600 + 5 * 60),
    ("25:10:00", 25 * 3600 + 10 * 60),
    ("8:05:00", 8 * 3600 + 5 * 60),
    ("00:00:00", 0),
    ("0:00:00", 0),
    ("23:59:59", 86_399),
    ("24:00:00", 86_400),
    ("47:59:59", 47 * 3600 + 59 * 60 + 59),
    ("99:59:59", MAX_GTFS_TIME_SECONDS),
]

INVALID_TIMES = [
    ("", "the value is empty"),
    (" 08:05:00", "whitespace"),
    ("08:05:00 ", "whitespace"),
    ("08:05:00\n", "whitespace"),
    ("-01:00:00", "negative times are not allowed"),
    ("08:05", "three parts"),
    ("08:05:00:00", "three parts"),
    ("08.05.00", "three parts"),
    ("8h05", "three parts"),
    ("ab:cd:ef", "digits 0-9"),
    ("08:-5:00", "digits 0-9"),
    ("٨:05:00", "digits 0-9"),  # an Arabic-Indic eight
    ("100:00:00", "at most two digits"),
    ("8:5:00", "exactly two digits"),
    ("08:05:0", "exactly two digits"),
    ("08:60:00", "minutes must be between 00 and 59"),
    ("08:99:00", "minutes must be between 00 and 59"),
    ("08:05:60", "seconds must be between 00 and 59"),
]


class TestParseGtfsTime:
    @pytest.mark.parametrize(("value", "expected"), VALID_TIMES)
    def test_valid_times(self, value, expected):
        assert parse_gtfs_time(value) == expected

    @pytest.mark.parametrize(("value", "reason"), INVALID_TIMES)
    def test_invalid_times_are_rejected_with_a_reason(self, value, reason):
        with pytest.raises(InvalidTimeError, match=reason):
            parse_gtfs_time(value)

    def test_error_quotes_the_value_and_the_expected_format(self):
        with pytest.raises(InvalidTimeError) as excinfo:
            parse_gtfs_time("25:61:00")
        message = str(excinfo.value)
        assert "'25:61:00'" in message
        assert "HH:MM:SS" in message

    def test_error_is_both_a_railpulse_error_and_a_value_error(self):
        with pytest.raises(InvalidTimeError) as excinfo:
            parse_gtfs_time("nonsense")
        assert isinstance(excinfo.value, RailPulseError)
        assert isinstance(excinfo.value, ValueError)

    @pytest.mark.parametrize("value", [None, float("nan"), 29_100, b"08:05:00"])
    def test_non_strings_raise_type_error(self, value):
        with pytest.raises(TypeError, match="must be a string"):
            parse_gtfs_time(value)


class TestFormatGtfsTime:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (29_100, "08:05:00"),
            (90_600, "25:10:00"),
            (0, "00:00:00"),
            (86_399, "23:59:59"),
            (86_400, "24:00:00"),
            (MAX_GTFS_TIME_SECONDS, "99:59:59"),
        ],
    )
    def test_formats_with_two_digit_fields(self, seconds, expected):
        assert format_gtfs_time(seconds) == expected

    def test_accepts_numpy_integers(self):
        assert format_gtfs_time(np.int64(90_600)) == "25:10:00"

    @pytest.mark.parametrize("seconds", [-1, MAX_GTFS_TIME_SECONDS + 1])
    def test_out_of_range_seconds_are_rejected(self, seconds):
        with pytest.raises(InvalidTimeError, match="between 0 and"):
            format_gtfs_time(seconds)

    @pytest.mark.parametrize("seconds", [1.5, 90_600.0, "90600", None, True])
    def test_non_integers_raise_type_error(self, seconds):
        with pytest.raises(TypeError, match="must be an integer"):
            format_gtfs_time(seconds)

    def test_round_trip_from_seconds(self):
        samples = [*range(0, MAX_GTFS_TIME_SECONDS + 1, 7_919), 86_400, MAX_GTFS_TIME_SECONDS]
        for seconds in samples:
            assert parse_gtfs_time(format_gtfs_time(seconds)) == seconds

    def test_one_digit_hours_are_written_with_two_digits(self):
        assert format_gtfs_time(parse_gtfs_time("8:00:00")) == "08:00:00"


class TestParseGtfsTimes:
    def test_parses_a_column_and_keeps_index_name_and_missing_values(self):
        values = pd.Series(["08:05:00", None, "25:10:00"], index=[10, 11, 12], name="arrival_time")
        result = parse_gtfs_times(values)

        assert str(result.dtype) == "Int64"
        assert result.name == "arrival_time"
        assert list(result.index) == [10, 11, 12]
        assert result[10] == 29_100
        assert pd.isna(result[11])
        assert result[12] == 90_600

    def test_invalid_value_raises_by_default(self):
        values = pd.Series(["08:05:00", "08:60:00", "bad"])
        with pytest.raises(InvalidTimeError, match="'08:60:00'"):
            parse_gtfs_times(values)

    def test_coerce_turns_invalid_values_into_missing_values(self):
        values = pd.Series(["08:05:00", "08:60:00", None])
        result = parse_gtfs_times(values, errors="coerce")

        invalid = values.notna() & result.isna()
        assert list(invalid) == [False, True, False]
        assert result[0] == 29_100

    def test_agrees_with_the_single_value_parser(self):
        values = [value for value, _ in VALID_TIMES + INVALID_TIMES]
        column = parse_gtfs_times(pd.Series(values), errors="coerce")

        for value, parsed in zip(values, column, strict=True):
            try:
                expected = parse_gtfs_time(value)
            except InvalidTimeError:
                assert pd.isna(parsed), value
            else:
                assert parsed == expected, value

    def test_empty_column(self):
        result = parse_gtfs_times(pd.Series([], dtype=object))
        assert len(result) == 0
        assert str(result.dtype) == "Int64"

    def test_unknown_errors_mode_is_rejected(self):
        with pytest.raises(ValueError, match="errors must be"):
            parse_gtfs_times(pd.Series(["08:05:00"]), errors="ignore")

    def test_parses_the_loaded_sample_feed(self, sample_feed_dir):
        stop_times = load_feed(sample_feed_dir).stop_times
        arrivals = parse_gtfs_times(stop_times["arrival_time"])

        assert arrivals.notna().sum() == stop_times["arrival_time"].notna().sum()
        trip_201 = arrivals[stop_times["trip_id"] == "201"]
        assert list(trip_201) == [24 * 3600 + 40 * 60, 24 * 3600 + 58 * 60, 25 * 3600 + 12 * 60]
