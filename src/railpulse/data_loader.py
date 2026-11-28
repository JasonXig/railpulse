"""Load GTFS Schedule feeds from a ZIP archive or an extracted directory.

The loader is deliberately a *raw* layer: every column is read as text, so an
identifier such as ``stop_id = "0100"`` keeps its leading zero and a GTFS time
such as ``25:10:00`` is kept exactly as written. Only empty fields become
missing values; strings such as ``"NA"`` or ``"None"`` stay text. Converting
values is left to separately tested steps: :mod:`railpulse.time_utils` parses
times and :mod:`railpulse.data_validation` checks the tables.

GTFS reference: https://gtfs.org/documentation/schedule/reference/
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Literal

import pandas as pd

from railpulse.errors import FeedLoadError, MissingTableError

#: Tables RailPulse needs, in the order they are reported.
REQUIRED_TABLES: tuple[str, ...] = ("stops", "routes", "trips", "stop_times")

#: Optional tables that are loaded when present, because they change how the
#: required tables should be read. ``frequencies.txt`` turns a trip into a
#: series of departures, so the summary needs to know whether it has any rows.
OPTIONAL_TABLES: tuple[str, ...] = ("frequencies",)

FeedSourceKind = Literal["zip", "directory"]


@dataclass(frozen=True, eq=False)
class GTFSFeed:
    """A GTFS feed held in memory as raw text tables.

    Attributes:
        source: Path the feed was loaded from.
        source_kind: ``"zip"`` or ``"directory"``.
        tables: DataFrames keyed by table name without the ``.txt`` suffix,
            for example ``"stop_times"``: every table in
            :data:`REQUIRED_TABLES`, plus any table in :data:`OPTIONAL_TABLES`
            that the feed contains. Every value is a ``str``; empty CSV fields
            are missing values (NaN). Treat the tables as read-only.
        file_names: Every ``.txt`` file at the top level of the feed, loaded
            or not, sorted by name.
    """

    source: Path
    source_kind: FeedSourceKind
    tables: dict[str, pd.DataFrame]
    file_names: tuple[str, ...]

    @property
    def stops(self) -> pd.DataFrame:
        return self.tables["stops"]

    @property
    def routes(self) -> pd.DataFrame:
        return self.tables["routes"]

    @property
    def trips(self) -> pd.DataFrame:
        return self.tables["trips"]

    @property
    def stop_times(self) -> pd.DataFrame:
        return self.tables["stop_times"]


def load_feed(source: str | Path) -> GTFSFeed:
    """Load the required GTFS tables from a ZIP archive or a directory.

    Tables in :data:`OPTIONAL_TABLES` are loaded too when the feed has them.

    Args:
        source: Path to a GTFS ``.zip`` file, or to a directory containing
            the extracted ``.txt`` files.

    Raises:
        MissingTableError: If any file in :data:`REQUIRED_TABLES` is absent.
        FeedLoadError: If the path does not exist, is neither a ZIP archive
            nor a directory, or a file being loaded cannot be parsed.
    """
    path = Path(source)
    if path.is_dir():
        return _load_directory(path)
    if path.is_file():
        if zipfile.is_zipfile(path):
            return _load_zip(path)
        raise FeedLoadError(
            f"{path} is neither a ZIP archive nor a directory. Pass a GTFS .zip "
            "file or a folder containing the feed's .txt files."
        )
    raise FeedLoadError(f"Feed path does not exist: {path}")


def _load_directory(directory: Path) -> GTFSFeed:
    file_names = _txt_names(entry.name for entry in directory.iterdir() if entry.is_file())
    nested = (entry.relative_to(directory).as_posix() for entry in directory.glob("*/*.txt"))
    _check_required_files(directory, file_names, nested, "directory")

    tables = {}
    for table in _tables_to_load(file_names):
        file_name = f"{table}.txt"
        with (directory / file_name).open("rb") as handle:
            tables[table] = _read_table(handle, file_name, directory)
    return GTFSFeed(directory, "directory", tables, file_names)


def _load_zip(archive_path: Path) -> GTFSFeed:
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = [info.filename for info in archive.infolist() if not info.is_dir()]
            file_names = _txt_names(name for name in members if "/" not in name)
            nested = (
                name for name in members if "/" in name and not name.startswith("__MACOSX/")
            )
            _check_required_files(archive_path, file_names, nested, "zip")

            tables = {}
            for table in _tables_to_load(file_names):
                file_name = f"{table}.txt"
                with _open_member(archive, archive_path, file_name) as handle:
                    tables[table] = _read_table(handle, file_name, archive_path)
    except zipfile.BadZipFile as exc:
        raise FeedLoadError(f"{archive_path} is not a readable ZIP archive: {exc}") from exc
    return GTFSFeed(archive_path, "zip", tables, file_names)


def _open_member(archive: zipfile.ZipFile, archive_path: Path, file_name: str) -> IO[bytes]:
    try:
        return archive.open(file_name)
    except NotImplementedError as exc:  # e.g. Deflate64, which zipfile can't decompress
        raise FeedLoadError(
            f"{file_name} in {archive_path} uses a compression method Python can't read "
            f"({exc}). Extract the ZIP and pass the folder instead."
        ) from exc


def _txt_names(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(name for name in names if name.endswith(".txt")))


def _tables_to_load(file_names: tuple[str, ...]) -> tuple[str, ...]:
    optional = tuple(table for table in OPTIONAL_TABLES if f"{table}.txt" in file_names)
    return REQUIRED_TABLES + optional


def _check_required_files(
    source: Path,
    present: Iterable[str],
    nested: Iterable[str],
    source_kind: FeedSourceKind,
) -> None:
    """Raise MissingTableError naming every required file that is absent.

    ``nested`` lists files found inside subfolders. A common packaging mistake
    is to zip the folder rather than its contents, so the error points out
    required files that are present but one level too deep.
    """
    present_set = set(present)
    missing = tuple(f"{t}.txt" for t in REQUIRED_TABLES if f"{t}.txt" not in present_set)
    if not missing:
        return

    message = f"GTFS feed {source} is missing required file(s): {', '.join(missing)}."
    misplaced = sorted(path for path in nested if PurePosixPath(path).name in missing)
    if misplaced:
        fix = (
            "re-create the ZIP from inside that folder"
            if source_kind == "zip"
            else "pass that subfolder instead"
        )
        message += (
            f" Found {', '.join(misplaced)} in a subfolder; GTFS files must be at "
            f"the top level of the feed, so {fix}."
        )
    raise MissingTableError(message, missing)


def _read_table(handle: IO[bytes], file_name: str, source: Path) -> pd.DataFrame:
    """Read one GTFS CSV file with every column as text."""
    try:
        return pd.read_csv(
            handle,
            dtype=str,
            keep_default_na=False,
            na_values=[""],
            encoding="utf-8-sig",  # GTFS is UTF-8; tolerate a byte-order mark
        )
    except pd.errors.EmptyDataError as exc:
        raise FeedLoadError(
            f"{file_name} in {source} is empty; a GTFS file needs at least a header row."
        ) from exc
    except pd.errors.ParserError as exc:
        raise FeedLoadError(
            f"{file_name} in {source} is not valid CSV: {str(exc).strip()}"
        ) from exc
    except UnicodeDecodeError as exc:
        raise FeedLoadError(
            f"{file_name} in {source} is not valid UTF-8 text, which GTFS requires: {exc}"
        ) from exc
