"""Write and print the results of a network analysis.

Output files are plain and reproducible: CSV and JSON without timestamps, so
running the same command on the same feed gives the same bytes, apart from the
PNG figures, which can differ slightly between matplotlib versions.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import asdict, dataclass
from pathlib import Path

import networkx as nx
import pandas as pd

from railpulse.network_builder import TRAVEL_TIME
from railpulse.network_metrics import NetworkSummary, NodeMetrics, Route
from railpulse.visualization import plot_centrality_ranking, plot_network, stop_label

STRUCTURE_NOTE = (
    "Centrality describes the network's structure. It doesn't measure passenger "
    "numbers, real-world importance or the risk of delays."
)
TRAVEL_TIME_NOTE = (
    "Travel times are medians of scheduled times between consecutive stops. A "
    "route's time adds them up, leaves out waiting and transfers, and may combine "
    "segments that no single trip runs end to end, so it is an optimistic estimate."
)
NO_SERVICE_DATE_NOTE = (
    "No service date is selected, so trip counts include every service calendar "
    "in the feed."
)

_LINE_WIDTH = 78


@dataclass(frozen=True)
class NetworkOutputs:
    """Paths of the files written by :func:`write_network_outputs`."""

    nodes_csv: Path
    edges_csv: Path
    summary_json: Path
    network_figure: Path
    ranking_figure: Path

    def paths(self) -> tuple[Path, ...]:
        return tuple(asdict(self).values())


def edges_table(graph: nx.DiGraph) -> pd.DataFrame:
    """One row per directed edge, sorted by from and to stop.

    Route IDs are joined with ``;``. Trip IDs are left out to keep the file
    small; they remain on the graph's edges.
    """
    rows = [
        {
            "from_stop_id": data["from_stop_id"],
            "to_stop_id": data["to_stop_id"],
            "route_ids": ";".join(data["route_ids"]),
            "trip_count": data["trip_count"],
            TRAVEL_TIME: data[TRAVEL_TIME],
            "min_travel_time_seconds": data["min_travel_time_seconds"],
            "max_travel_time_seconds": data["max_travel_time_seconds"],
            "interpolated_trip_count": data["interpolated_trip_count"],
        }
        for _, _, data in graph.edges(data=True)
    ]
    columns = ["from_stop_id", "to_stop_id", "route_ids", "trip_count", TRAVEL_TIME,
               "min_travel_time_seconds", "max_travel_time_seconds", "interpolated_trip_count"]
    table = pd.DataFrame(rows, columns=columns)
    return table.sort_values(["from_stop_id", "to_stop_id"], ignore_index=True)


def write_network_outputs(
    graph: nx.DiGraph,
    summary: NetworkSummary,
    metrics: NodeMetrics,
    output_dir: str | Path,
    *,
    credit: str | None = None,
) -> NetworkOutputs:
    """Write the node and edge tables, a JSON summary and two figures.

    Tables and the summary go to ``output_dir/reports``; figures go to
    ``output_dir/figures``. Existing files with the same names are replaced.
    ``credit``, such as a data attribution, is printed on both figures and
    stored in the summary.
    """
    output_dir = Path(output_dir)
    reports, figures = output_dir / "reports", output_dir / "figures"
    reports.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)

    outputs = NetworkOutputs(
        nodes_csv=reports / "network_nodes.csv",
        edges_csv=reports / "network_edges.csv",
        summary_json=reports / "network_summary.json",
        network_figure=figures / "network_overview.png",
        ranking_figure=figures / "centrality_ranking.png",
    )
    metrics.table.to_csv(outputs.nodes_csv, index=False, lineterminator="\n")
    edges_table(graph).to_csv(outputs.edges_csv, index=False, lineterminator="\n")
    document = {
        "source": graph.graph.get("source"),
        "credit": credit,
        "summary": asdict(summary),
        "interpolated_stop_times": graph.graph.get("interpolated_stop_times", 0),
        "betweenness": {
            "weight": TRAVEL_TIME,
            "normalized": True,
            "approximate": metrics.betweenness_approximate,
            "sample_size": metrics.betweenness_sample_size,
        },
    }
    outputs.summary_json.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    plot_network(graph, metrics, outputs.network_figure, credit=credit)
    plot_centrality_ranking(metrics, outputs.ranking_figure, credit=credit)
    return outputs


def format_network_report(
    graph: nx.DiGraph,
    summary: NetworkSummary,
    metrics: NodeMetrics,
    *,
    route: Route | None = None,
    outputs: NetworkOutputs | None = None,
    top: int = 10,
) -> str:
    """Render the analysis as plain text for the terminal."""
    level = "platforms merged into stations" if summary.merge_platforms else "every stop separate"
    lines = [
        "RailPulse network analysis",
        f"Feed: {graph.graph.get('source')} ({level})",
        "",
    ]
    counts = [
        ("Nodes", summary.node_count),
        ("Directed edges", summary.edge_count),
        ("Strongly connected groups", summary.strongly_connected_components),
        ("Weakly connected groups", summary.weakly_connected_components),
        ("Edges with interpolated times", summary.interpolated_edges),
        ("Edges with 0 s travel time", summary.zero_travel_time_edges),
    ]
    width = max(len(label) for label, _ in counts)
    lines += [f"  {label:<{width}}  {value:>7,}" for label, value in counts]

    ranked = metrics.table.head(top)
    lines += ["", f"Top {len(ranked)} stops by betweenness centrality"]
    names = [stop_label(row.stop_name, row.stop_id) for row in ranked.itertuples()]
    name_width = max([len("Stop"), *(len(name) for name in names)])
    lines.append(f"  {'Rank':>4}  {'Stop':<{name_width}}  {'Betweenness':>11}  {'In':>3}  {'Out':>3}")
    for rank, (name, row) in enumerate(zip(names, ranked.itertuples(), strict=True), start=1):
        lines.append(
            f"  {rank:>4}  {name:<{name_width}}  {row.betweenness_centrality:>11.3f}  "
            f"{row.in_degree:>3}  {row.out_degree:>3}"
        )

    if route is not None:
        lines += ["", f"Fastest scheduled route: {format_duration(route.travel_time_seconds)}"]
        stops = [stop_label(name, stop) for stop, name in zip(route.stop_ids, route.stop_names, strict=True)]
        lines.append(f"  {stops[0]}")
        for stop, leg in zip(stops[1:], route.leg_travel_times_seconds, strict=True):
            lines.append(f"  -> {stop}  (+{format_duration(leg)})")

    if outputs is not None:
        lines += ["", "Files written"]
        lines += [f"  {path}" for path in outputs.paths()]

    notes = [STRUCTURE_NOTE, TRAVEL_TIME_NOTE, NO_SERVICE_DATE_NOTE]
    if metrics.betweenness_approximate:
        notes.append(
            "The network is too large to compute betweenness exactly in reasonable time, "
            f"so it was estimated from {metrics.betweenness_sample_size} sampled source stops."
        )
    interpolated = graph.graph.get("interpolated_stop_times", 0)
    if interpolated:
        notes.append(
            f"{interpolated:,} stop {'time has' if interpolated == 1 else 'times have'} no "
            "scheduled time; travel times there were interpolated by stop count."
        )
    lines += ["", "Notes"]
    for note in notes:
        lines += textwrap.wrap(note, _LINE_WIDTH, initial_indent="  - ", subsequent_indent="    ")
    return "\n".join(lines)


def format_duration(seconds: float) -> str:
    """Write a duration rounded to whole seconds, such as ``"31 min"`` or ``"12 min 20 s"``.

    >>> format_duration(1860.0)
    '31 min'
    >>> format_duration(740.4)
    '12 min 20 s'
    >>> format_duration(45)
    '45 s'
    """
    total = round(seconds)
    minutes, secs = divmod(total, 60)
    if minutes and secs:
        return f"{minutes} min {secs} s"
    return f"{minutes} min" if minutes else f"{secs} s"
