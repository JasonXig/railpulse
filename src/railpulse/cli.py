"""Command-line interface for RailPulse.

Usage::

    railpulse summary --feed PATH
    python -m railpulse.cli summary --feed PATH

Exit codes: 0 on success, 1 when RailPulse reports a problem with the input
(for example a missing GTFS file), 2 for invalid command-line usage.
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
        help="print row counts of the core GTFS tables",
        description=(
            "Load a GTFS feed and print the row counts of stops.txt, routes.txt, "
            "trips.txt and stop_times.txt."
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
    feed = load_feed(args.feed)
    print(format_summary(summarize_feed(feed)))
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
