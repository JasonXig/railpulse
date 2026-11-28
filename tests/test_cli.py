"""Tests for the railpulse command-line interface."""

from __future__ import annotations

import re
import subprocess
import sys

import pytest

from railpulse import __version__
from railpulse.cli import main


def test_summary_prints_the_counts(sample_feed_dir, capsys):
    exit_code = main(["summary", "--feed", str(sample_feed_dir)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    for name, rows in [("stops", 5), ("routes", 3), ("trips", 6), ("stop_times", 19)]:
        assert re.search(rf"^  {name}\.txt +{rows}$", captured.out, re.MULTILINE), name


def test_summary_reads_a_zip(sample_feed_dir, make_zip, capsys):
    assert main(["summary", "--feed", str(make_zip(sample_feed_dir))]) == 0
    assert "(zip)" in capsys.readouterr().out


def test_load_problem_is_one_line_on_stderr(feed_copy, capsys):
    (feed_copy / "routes.txt").unlink()

    exit_code = main(["summary", "--feed", str(feed_copy)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert captured.err.startswith("railpulse: error: ")
    assert "routes.txt" in captured.err
    assert "Traceback" not in captured.err


def test_validation_error_prints_the_report_and_exits_1(feed_copy, capsys):
    path = feed_copy / "stop_times.txt"
    path.write_text(path.read_text(encoding="utf-8").replace(",0300,3,1", ",9999,3,1", 1), encoding="utf-8")

    exit_code = main(["summary", "--feed", str(feed_copy)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "ERROR stop_times.txt" in captured.out
    assert re.search(r"^  stops\.txt +5$", captured.out, re.MULTILINE)
    assert captured.err == (
        "railpulse: error: the feed failed validation with 1 error; see the report above.\n"
    )


def test_validation_warnings_do_not_change_the_exit_code(feed_copy, capsys):
    with (feed_copy / "routes.txt").open("a", encoding="utf-8") as routes:
        routes.write("04,RPDEMO,U,Unused Route,2\n")

    exit_code = main(["summary", "--feed", str(feed_copy)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "WARNING routes.txt: 1 route has no trips in trips.txt." in captured.out
    assert captured.err == ""


def test_summary_requires_a_feed(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["summary"])

    assert excinfo.value.code == 2
    assert "--feed" in capsys.readouterr().err


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main([])

    assert excinfo.value.code == 2
    assert "COMMAND" in capsys.readouterr().err


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])

    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == f"railpulse {__version__}"


def test_documented_module_command_runs(sample_feed_dir):
    """`python -m railpulse.cli summary --feed PATH` works end to end."""
    result = subprocess.run(
        [sys.executable, "-m", "railpulse.cli", "summary", "--feed", str(sample_feed_dir)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "stop_times.txt" in result.stdout
