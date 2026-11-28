"""Command-line interface for RailPulse.

Usage::

    railpulse summary --feed PATH
    python -m railpulse.cli summary --feed PATH

Exit codes: 0 on success, 1 when RailPulse reports a problem with the input
(for example a missing GTFS file, or a feed that fails validation), 2 for
invalid command-line usage. Validation warnings don't change the exit code.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from railpulse import __version__
from railpulse.data_loader import load_feed
from railpulse.errors import RailPulseError
from railpulse.summary import format_summary, summarize_feed

PROG = "railpulse"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Analyze railway timetables published as GTFS Schedule feeds.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    summary = commands.add_parser(
        "summary",
        help="validate a feed and print the row counts of its core tables",
        description=(
            "Load a GTFS feed, print the row counts of stops.txt, routes.txt, "
            "trips.txt and stop_times.txt, and report validation problems. Exits "
            "with code 1 if validation finds an error."
        ),
    )
    summary.add_argument(
        "--feed",
        required=True,
        type=Path,
        metavar="PATH",
        help="GTFS .zip file or directory containing the extracted .txt files",
    )
    summary.set_defaults(handler=_run_summary)
    return parser


def _run_summary(args: argparse.Namespace) -> int:
    summary = summarize_feed(load_feed(args.feed))
    print(format_summary(summary))
    errors = len(summary.validation.errors)
    if errors:
        print(
            f"{PROG}: error: the feed failed validation with {errors} "
            f"error{'' if errors == 1 else 's'}; see the report above.",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return its exit code."""
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except RailPulseError as exc:
        print(f"{PROG}: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
