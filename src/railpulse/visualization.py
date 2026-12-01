"""Figures for the network analysis.

The figures are static PNG files for reports and the README. They share one
look: a single highlight color for the stops a figure is about, neutral grays
for everything else, solid hairline gridlines, and text in ink colors rather
than the highlight color. Every figure has a table twin among the CSV reports,
so no value can be read only from a picture.

Figures are drawn on ``matplotlib.figure.Figure`` objects directly, without
pyplot, so they don't depend on a display or a GUI backend.
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path

import networkx as nx
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from railpulse.network_metrics import NodeMetrics

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
BASELINE = "#c3c2b7"
HIGHLIGHT = "#2a78d6"  # slot 1 of the reference categorical palette; >= 3:1 on SURFACE
OTHER_STOP = "#a3a19a"

_DPI = 150


def plot_centrality_ranking(
    metrics: NodeMetrics, path: str | Path, *, top: int = 15, credit: str | None = None
) -> Path:
    """Draw a ranked bar chart of the stops with the highest betweenness.

    Stops with a betweenness of 0, which lie on no other stops' fastest route,
    are left out rather than drawn as empty rows; the subtitle says how many.
    ``credit``, such as a data attribution, is added as the subtitle's last
    line, so it stays with the figure if the image is shared on its own. Its
    table twin is the node metrics CSV.
    """
    nonzero = metrics.table[metrics.table["betweenness_centrality"] > 0]
    table = nonzero.head(top)
    labels = [stop_label(row.stop_name, row.stop_id) for row in table.itertuples()]
    positions = list(range(len(table)))[::-1]  # highest value at the top

    figure = Figure(figsize=(8, 1.6 + 0.34 * max(len(table), 1)), facecolor=SURFACE,
                    layout="constrained")
    axes = figure.add_subplot()
    axes.barh(positions, table["betweenness_centrality"], height=0.62, color=HIGHLIGHT)
    axes.set_yticks(positions, labels)
    largest = float(table["betweenness_centrality"].max()) if len(table) else 0.0
    axes.set_xlim(0, largest * 1.08 if largest > 0 else 1)

    caveat = "Weighted by median scheduled travel time. Structure only: not passengers or risk."
    if metrics.betweenness_approximate:
        caveat += f" Estimated from {metrics.betweenness_sample_size} sampled source stops."
    zero = len(metrics.table) - len(nonzero)
    if zero:
        caveat += f" {zero} {'stop' if zero == 1 else 'stops'} with zero betweenness not shown."
    title = (f"Top {len(table)} stops by betweenness centrality" if len(table)
             else "No stop lies on another pair of stops' fastest route")
    _titles(figure, axes, title, _with_credit(textwrap.fill(caveat, 64), credit))
    axes.set_xlabel("Share of other stops' fastest scheduled routes that pass through the stop",
                    color=INK_SECONDARY)
    _style_axes(axes, grid_axis="x")
    return _save(figure, path)


def plot_network(
    graph: nx.DiGraph,
    metrics: NodeMetrics,
    path: str | Path,
    *,
    label_top: int = 5,
    credit: str | None = None,
) -> Path:
    """Draw the network, highlighting and naming the stops with the highest betweenness.

    Stops are placed at their coordinates when every stop has them, and by a
    force-directed layout with a fixed seed otherwise. A line joins two stops
    that have scheduled service between them in either direction. Its width
    shows the number of trips, both directions combined. ``credit`` is added
    as the subtitle's last line, as for :func:`plot_centrality_ranking`. Its
    table twin is the edge CSV.
    """
    positions, geographic = _positions(graph)
    figure = Figure(figsize=(8, 8), facecolor=SURFACE, layout="constrained")
    axes = figure.add_subplot()

    trips_between: dict[tuple[str, str], int] = {}
    for from_node, to_node, data in graph.edges(data=True):
        pair = tuple(sorted((from_node, to_node)))
        trips_between[pair] = trips_between.get(pair, 0) + data["trip_count"]
    most_trips = max(trips_between.values(), default=1)
    for (a, b), trips in sorted(trips_between.items()):
        (xa, ya), (xb, yb) = positions[a], positions[b]
        axes.plot([xa, xb], [ya, yb], color=BASELINE, linewidth=0.6 + 2.4 * trips / most_trips,
                  solid_capstyle="round", zorder=1)

    ranked = metrics.table[metrics.table["betweenness_centrality"] > 0].head(label_top)
    highlighted = set(ranked["stop_id"])
    others = [node for node in graph.nodes if node not in highlighted]
    axes.scatter([positions[n][0] for n in others], [positions[n][1] for n in others],
                 s=22, color=OTHER_STOP, edgecolors=SURFACE, linewidths=1.5, zorder=2)
    axes.scatter([positions[n][0] for n in ranked["stop_id"]],
                 [positions[n][1] for n in ranked["stop_id"]],
                 s=70, color=HIGHLIGHT, edgecolors=SURFACE, linewidths=2, zorder=3)
    for row in ranked.itertuples():
        axes.annotate(stop_label(row.stop_name, row.stop_id), positions[row.stop_id],
                      xytext=(7, 5), textcoords="offset points", fontsize=8.5, color=INK,
                      zorder=4)

    merged = [stop_ids != (node,) for node, stop_ids in graph.nodes(data="stop_ids")]
    unit = "stations" if merged and all(merged) else "stations and stops" if any(merged) else "stops"
    title = (f"Scheduled stop-to-stop network: {graph.number_of_nodes()} {unit}, "
             f"{graph.number_of_edges()} directed connections")
    if geographic:
        latitudes = [y for _, y in positions.values()]
        axes.set_aspect(1 / math.cos(math.radians(sum(latitudes) / len(latitudes))))
        axes.set_xlabel("Longitude (degrees)", color=INK_SECONDARY)
        axes.set_ylabel("Latitude (degrees)", color=INK_SECONDARY)
        _style_axes(axes, grid_axis=None)
        subtitle = "Stops at their coordinates from stops.txt (not a map projection)."
    else:
        axes.set_axis_off()
        subtitle = "Stops placed by a force-directed layout: the feed lacks coordinates."
    _titles(figure, axes, title, _with_credit(subtitle, credit))

    legend = [
        Line2D([], [], marker="o", linestyle="", markersize=8, color=HIGHLIGHT,
               label=f"Top {len(ranked)} by betweenness centrality"),
        Line2D([], [], marker="o", linestyle="", markersize=5, color=OTHER_STOP,
               label="Other stops"),
        Line2D([], [], color=BASELINE, linewidth=2.2,
               label="Scheduled service; wider = more trips (both directions)"),
    ]
    axes.legend(handles=legend, loc="best", frameon=False, fontsize=8.5, labelcolor=INK_SECONDARY)
    return _save(figure, path)


def _positions(graph: nx.DiGraph) -> tuple[dict[str, tuple[float, float]], bool]:
    """Coordinates as (longitude, latitude) if every node has them, else a layout."""
    coordinates = {
        node: (data.get("stop_lon"), data.get("stop_lat")) for node, data in graph.nodes(data=True)
    }
    if coordinates and all(x is not None and y is not None for x, y in coordinates.values()):
        return coordinates, True
    layout = nx.spring_layout(graph.to_undirected(), seed=0)
    return {node: (float(x), float(y)) for node, (x, y) in layout.items()}, False


def stop_label(name: str | None, stop_id: str) -> str:
    """Name a stop as "Name (ID)", or just its ID when it has no name."""
    return f"{name} ({stop_id})" if name else stop_id


def _with_credit(subtitle: str, credit: str | None) -> str:
    return f"{subtitle}\n{textwrap.fill(credit, 64)}" if credit else subtitle


def _titles(figure: Figure, axes: Axes, title: str, subtitle: str) -> None:
    figure.suptitle(title, x=0.02, ha="left", fontsize=12, color=INK)
    axes.set_title(subtitle, loc="left", fontsize=9, color=INK_SECONDARY)


def _style_axes(axes: Axes, *, grid_axis: str | None) -> None:
    axes.set_facecolor(SURFACE)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(BASELINE)
    axes.tick_params(colors=INK_MUTED, labelcolor=INK_SECONDARY, labelsize=8.5)
    if grid_axis is not None:
        axes.grid(axis=grid_axis, color=GRIDLINE, linewidth=0.8, linestyle="-")
        axes.set_axisbelow(True)
        axes.spines["left"].set_visible(False)
        axes.tick_params(axis="y", length=0)


def _save(figure: Figure, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=_DPI, facecolor=SURFACE)
    return path
