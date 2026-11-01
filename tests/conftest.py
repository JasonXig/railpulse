"""Shared fixtures: the synthetic sample feed and helpers to build broken copies of it."""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

SAMPLE_FEED_DIR = Path(__file__).resolve().parents[1] / "data" / "sample" / "synthetic_gtfs"


@pytest.fixture
def sample_feed_dir() -> Path:
    """The committed synthetic feed. Tests may read it but must not modify it."""
    return SAMPLE_FEED_DIR


@pytest.fixture
def feed_copy(tmp_path: Path) -> Path:
    """A writable copy of the sample feed that a test may break on purpose."""
    return Path(shutil.copytree(SAMPLE_FEED_DIR, tmp_path / "feed"))


@pytest.fixture
def make_zip(tmp_path: Path) -> Callable[..., Path]:
    """Return a function that zips the files of a feed directory into tmp_path.

    With ``subfolder``, the files go inside that folder in the archive: the
    common mistake of zipping a folder instead of its contents.
    """

    def _make_zip(directory: Path, name: str = "feed.zip", subfolder: str = "") -> Path:
        archive_path = tmp_path / name
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(directory.iterdir()):
                archive.write(file, f"{subfolder}/{file.name}" if subfolder else file.name)
        return archive_path

    return _make_zip
