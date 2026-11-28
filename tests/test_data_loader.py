"""Tests for railpulse.data_loader: reading feeds and reporting load problems."""

from __future__ import annotations

import shutil
import zipfile

import pandas as pd
import pytest

from railpulse.data_loader import REQUIRED_TABLES, load_feed
from railpulse.errors import FeedLoadError, MissingTableError, RailPulseError

EXPECTED_ROWS = {"stops": 5, "routes": 3, "trips": 6, "stop_times": 19}


# --- Loading the sample feed ---------------------------------------------------


def test_loads_required_tables_from_directory(sample_feed_dir):
    feed = load_feed(sample_feed_dir)

    assert feed.source == sample_feed_dir
    assert feed.source_kind == "directory"
    assert tuple(feed.tables) == REQUIRED_TABLES
    assert {name: len(table) for name, table in feed.tables.items()} == EXPECTED_ROWS


def test_accepts_a_string_path(sample_feed_dir):
    assert len(load_feed(str(sample_feed_dir)).stops) == EXPECTED_ROWS["stops"]


def test_table_properties_return_the_loaded_tables(sample_feed_dir):
    feed = load_feed(sample_feed_dir)

    assert feed.stops is feed.tables["stops"]
    assert feed.routes is feed.tables["routes"]
    assert feed.trips is feed.tables["trips"]
    assert feed.stop_times is feed.tables["stop_times"]


def test_zip_and_directory_load_identical_tables(sample_feed_dir, make_zip):
    from_directory = load_feed(sample_feed_dir)
    from_zip = load_feed(make_zip(sample_feed_dir))

    assert from_zip.source_kind == "zip"
    assert from_zip.file_names == from_directory.file_names
    for table in REQUIRED_TABLES:
        pd.testing.assert_frame_equal(from_zip.tables[table], from_directory.tables[table])


def test_lists_every_txt_file_at_the_top_level(sample_feed_dir):
    assert load_feed(sample_feed_dir).file_names == (
        "agency.txt",
        "calendar.txt",
        "feed_info.txt",
        "routes.txt",
        "stop_times.txt",
        "stops.txt",
        "trips.txt",
    )


def test_ignores_files_that_are_not_txt(feed_copy):
    (feed_copy / "README.md").write_text("notes", encoding="utf-8")

    assert "README.md" not in load_feed(feed_copy).file_names


FREQUENCIES = "trip_id,start_time,end_time,headway_secs\n301,06:00:00,10:00:00,1800\n"


@pytest.mark.parametrize("packaging", ["directory", "zip"])
def test_loads_frequencies_when_present(feed_copy, make_zip, packaging):
    (feed_copy / "frequencies.txt").write_text(FREQUENCIES, encoding="utf-8")
    feed = load_feed(feed_copy if packaging == "directory" else make_zip(feed_copy))

    assert tuple(feed.tables) == (*REQUIRED_TABLES, "frequencies")
    assert feed.tables["frequencies"]["headway_secs"].tolist() == ["1800"]


def test_unreadable_frequencies_file_is_reported(feed_copy):
    (feed_copy / "frequencies.txt").write_text("", encoding="utf-8")

    with pytest.raises(FeedLoadError, match="frequencies.txt .* is empty"):
        load_feed(feed_copy)


# --- Values stay raw text ------------------------------------------------------


def test_identifiers_keep_leading_zeros(sample_feed_dir):
    feed = load_feed(sample_feed_dir)

    assert feed.stops["stop_id"].tolist() == ["0100", "0200", "0300", "0400", "0500"]
    assert feed.routes["route_id"].tolist() == ["01", "02", "03"]
    assert feed.trips["trip_id"].tolist() == ["101", "102", "151", "201", "301", "302"]


def test_every_value_is_text_or_missing(sample_feed_dir):
    feed = load_feed(sample_feed_dir)

    for name, table in feed.tables.items():
        for column in table.columns:
            values = table[column].dropna()
            assert all(isinstance(value, str) for value in values), f"{name}.{column}"


def test_numbers_are_not_reformatted(sample_feed_dir):
    # Parsed as a float, "40.0000" would come back as 40.0.
    assert load_feed(sample_feed_dir).stops.loc[0, "stop_lat"] == "40.0000"


def test_gtfs_times_are_kept_verbatim(sample_feed_dir):
    stop_times = load_feed(sample_feed_dir).stop_times
    night_trip = stop_times[stop_times["trip_id"] == "201"]

    assert night_trip["arrival_time"].tolist() == ["24:40:00", "24:58:00", "25:12:00"]
    assert stop_times.loc[0, "departure_time"] == "8:00:00"  # one-digit hour, not padded


def test_row_order_of_the_file_is_preserved(sample_feed_dir):
    # Sorting by stop_sequence is the network builder's job, not the loader's.
    stop_times = load_feed(sample_feed_dir).stop_times
    trip_151 = stop_times[stop_times["trip_id"] == "151"]

    assert trip_151["stop_sequence"].tolist() == ["2", "1", "4", "3"]


def test_only_empty_fields_are_missing(sample_feed_dir):
    stop_times = load_feed(sample_feed_dir).stop_times
    times = stop_times[["arrival_time", "departure_time"]]
    blank = (stop_times["trip_id"] == "102") & (stop_times["stop_id"] == "0200")

    assert times[blank].isna().all(axis=None)
    assert times[~blank].notna().all(axis=None)


def test_na_like_strings_stay_text(feed_copy):
    (feed_copy / "stops.txt").write_text(
        "stop_id,stop_name,stop_lat,stop_lon\nNA,None,0.0,0.0\nnull,N/A,1.0,1.0\n",
        encoding="utf-8",
    )
    stops = load_feed(feed_copy).stops

    assert stops["stop_id"].tolist() == ["NA", "null"]
    assert stops["stop_name"].tolist() == ["None", "N/A"]


def test_utf8_text_and_quoted_commas(sample_feed_dir):
    long_names = load_feed(sample_feed_dir).routes.set_index("route_id")["route_long_name"]

    assert long_names["01"] == "Alderbrook Junction – Dunmore Hill Local"
    assert long_names["02"] == "Alderbrook Junction – Dunmore Hill Express, night service"


def test_byte_order_mark_is_removed_from_the_header(feed_copy):
    path = feed_copy / "stops.txt"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())

    assert load_feed(feed_copy).stops.columns[0] == "stop_id"


def test_header_only_file_loads_as_an_empty_table(feed_copy):
    (feed_copy / "routes.txt").write_text("route_id,route_type\n", encoding="utf-8")
    routes = load_feed(feed_copy).routes

    assert routes.empty
    assert list(routes.columns) == ["route_id", "route_type"]


# --- Missing files -------------------------------------------------------------


@pytest.mark.parametrize("table", REQUIRED_TABLES)
def test_missing_required_file_is_reported(feed_copy, table):
    (feed_copy / f"{table}.txt").unlink()

    with pytest.raises(MissingTableError) as excinfo:
        load_feed(feed_copy)

    assert excinfo.value.missing_files == (f"{table}.txt",)
    assert f"{table}.txt" in str(excinfo.value)


def test_all_missing_files_are_reported_together(feed_copy):
    (feed_copy / "trips.txt").unlink()
    (feed_copy / "stops.txt").unlink()

    with pytest.raises(MissingTableError) as excinfo:
        load_feed(feed_copy)

    assert excinfo.value.missing_files == ("stops.txt", "trips.txt")


def test_optional_files_may_be_absent(feed_copy):
    for name in ("agency.txt", "calendar.txt", "feed_info.txt"):
        (feed_copy / name).unlink()

    feed = load_feed(feed_copy)

    assert feed.file_names == ("routes.txt", "stop_times.txt", "stops.txt", "trips.txt")


def test_missing_file_in_a_zip_is_reported(feed_copy, make_zip):
    (feed_copy / "stop_times.txt").unlink()

    with pytest.raises(MissingTableError) as excinfo:
        load_feed(make_zip(feed_copy))

    assert excinfo.value.missing_files == ("stop_times.txt",)


def test_zip_with_files_in_a_subfolder_gets_a_hint(sample_feed_dir, make_zip):
    with pytest.raises(MissingTableError) as excinfo:
        load_feed(make_zip(sample_feed_dir, subfolder="gtfs"))

    message = str(excinfo.value)
    assert excinfo.value.missing_files == tuple(f"{t}.txt" for t in REQUIRED_TABLES)
    assert "gtfs/stops.txt" in message
    assert "re-create the ZIP from inside that folder" in message


def test_directory_with_files_in_a_subfolder_gets_a_hint(tmp_path, sample_feed_dir):
    shutil.copytree(sample_feed_dir, tmp_path / "download" / "gtfs")

    with pytest.raises(MissingTableError, match="pass that subfolder instead"):
        load_feed(tmp_path / "download")


def test_load_errors_share_one_base_class():
    # The CLI relies on this to report problems without a traceback.
    assert issubclass(MissingTableError, FeedLoadError)
    assert issubclass(FeedLoadError, RailPulseError)


# --- Unusable paths and files --------------------------------------------------


def test_nonexistent_path_is_reported(tmp_path):
    with pytest.raises(FeedLoadError, match="does not exist"):
        load_feed(tmp_path / "no_such_feed.zip")


@pytest.mark.parametrize("name", ["stops.txt", "feed.zip"])
def test_regular_file_that_is_not_a_zip_is_reported(tmp_path, name):
    path = tmp_path / name
    path.write_text("stop_id\n0100\n", encoding="utf-8")

    with pytest.raises(FeedLoadError, match="neither a ZIP archive nor a directory"):
        load_feed(path)


def test_corrupted_zip_is_reported(tmp_path, sample_feed_dir):
    archive = tmp_path / "corrupted.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        for file in sorted(sample_feed_dir.iterdir()):
            zf.write(file, file.name)
    # Change one stored byte of stops.txt so its CRC-32 check fails on read.
    data = archive.read_bytes()
    archive.write_bytes(data.replace(b"Alderbrook Junction,40", b"Alderbrook Junction,41", 1))

    with pytest.raises(FeedLoadError, match="not a readable ZIP archive"):
        load_feed(archive)


def test_unsupported_zip_compression_is_reported(tmp_path, sample_feed_dir):
    archive = tmp_path / "deflate64.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        for file in sorted(sample_feed_dir.iterdir()):
            zf.write(file, file.name)
    # Relabel every entry as Deflate64 (method 9) in both the local and the
    # central headers; zipfile lists such entries but can't decompress them.
    data = bytearray(archive.read_bytes())
    for signature, method_offset in ((b"PK\x03\x04", 8), (b"PK\x01\x02", 10)):
        start = data.find(signature)
        while start != -1:
            data[start + method_offset : start + method_offset + 2] = (9).to_bytes(2, "little")
            start = data.find(signature, start + len(signature))
    archive.write_bytes(bytes(data))

    with pytest.raises(FeedLoadError, match="Extract the ZIP and pass the folder instead"):
        load_feed(archive)


def test_empty_file_is_reported(feed_copy):
    (feed_copy / "trips.txt").write_bytes(b"")

    with pytest.raises(FeedLoadError, match=r"trips\.txt .* is empty"):
        load_feed(feed_copy)


def test_malformed_csv_is_reported_with_its_line_number(feed_copy):
    with (feed_copy / "stop_times.txt").open("a", encoding="utf-8") as file:
        file.write("302,09:12:00,09:12:00,0300,3,1,unexpected\n")

    with pytest.raises(FeedLoadError, match=r"stop_times\.txt .* not valid CSV.*line 21"):
        load_feed(feed_copy)


def test_non_utf8_file_is_reported(feed_copy):
    (feed_copy / "stops.txt").write_bytes("stop_id,stop_name\n0100,Café\n".encode("cp1252"))

    with pytest.raises(FeedLoadError, match=r"stops\.txt .* not valid UTF-8"):
        load_feed(feed_copy)
