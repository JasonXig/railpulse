"""Command-line interface for RailPulse.

Usage::

    railpulse summary --feed PATH
    railpulse network --feed PATH [--output DIR] [--stop-level] [--path FROM TO] [--credit TEXT]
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
from railpulse.network_builder import build_network
from railpulse.network_metrics import node_metrics, shortest_path, summarize_network
from railpulse.network_report import format_network_report, write_network_outputs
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
    _add_feed_argument(summary)
    summary.set_defaults(handler=_run_summary)

    network = commands.add_parser(
        "network",
        help="build the stop-to-stop network and measure its structure",
        description=(
            "Build a directed network of scheduled service, compute degree and "
            "betweenness centrality, and write CSV/JSON reports and figures. The "
            "feed must pass validation."
        ),
    )
    _add_feed_argument(network)
    network.add_argument(
        "--output",
        type=Path,
        default=Path("outputs"),
        metavar="DIR",
        help="folder for reports/ and figures/ (default: outputs)",
    )
    network.add_argument(
        "--stop-level",
        action="store_true",
        help="keep platforms as separate nodes instead of merging them into stations",
    )
    network.add_argument(
        "--path",
        nargs=2,
        metavar=("FROM", "TO"),
        help="also print the fastest scheduled route between two stop IDs",
    )
    network.add_argument(
        "--credit",
        metavar="TEXT",
        help="data attribution to print on the figures, such as the feed's publisher and date",
    )
    network.add_argument(
        "--top",
        type=int,
        default=10,
        metavar="N",
        help="how many stops to list by betweenness (default: 10)",
    )
    network.set_defaults(handler=_run_network)
    return parser


def _add_feed_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--feed",
        required=True,
        type=Path,
        metavar="PATH",
        help="GTFS .zip file or directory containing the extracted .txt files",
    )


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


def _run_network(args: argparse.Namespace) -> int:
    graph = build_network(load_feed(args.feed), merge_platforms=not args.stop_level)
    summary = summarize_network(graph)
    metrics = node_metrics(graph)
    route = shortest_path(graph, *args.path) if args.path else None  # checked before writing
    outputs = write_network_outputs(graph, summary, metrics, args.output, credit=args.credit)
    print(format_network_report(graph, summary, metrics, route=route, outputs=outputs, top=args.top))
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
