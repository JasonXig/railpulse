"""Measure the structure of a stop-to-stop network.

All measures here describe the network's *structure*. A stop with high
betweenness centrality lies on many of the fastest scheduled routes between
other stops. That doesn't measure how many passengers use it, how important it
is in reality, or how likely it is to cause delays.

Travel times are the edges' median scheduled travel times. Route lengths add
them up, and so leave out waiting and transfer time between trips.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import networkx as nx
import pandas as pd

from railpulse.errors import NetworkError
from railpulse.network_builder import TRAVEL_TIME

#: Up to this many nodes, betweenness centrality is computed exactly.
EXACT_BETWEENNESS_LIMIT = 2_000

#: Above the limit, betweenness is estimated from this many sampled source stops.
BETWEENNESS_SAMPLE_SIZE = 500


@dataclass(frozen=True)
class NetworkSummary:
    """Size and shape of a network.

    Attributes:
        node_count: Stops, or stations when platforms are merged.
        edge_count: Directed stop-to-stop connections.
        weakly_connected_components: Groups of nodes linked when direction is
            ignored.
        strongly_connected_components: Groups in which every node can reach
            every other node in the direction of travel.
        zero_travel_time_edges: Edges with a median travel time of 0 seconds,
            for example between nearby stops in a timetable that only gives
            minutes.
        interpolated_edges: Edges where at least one trip's time involves an
            interpolated stop time.
        merge_platforms: Whether platforms were merged into stations.
    """

    node_count: int
    edge_count: int
    weakly_connected_components: int
    strongly_connected_components: int
    zero_travel_time_edges: int
    interpolated_edges: int
    merge_platforms: bool


@dataclass(frozen=True)
class NodeMetrics:
    """Degree and centrality of every node.

    Attributes:
        table: One row per node, sorted by betweenness centrality (highest
            first) and then by ``stop_id``. Columns: ``stop_id``,
            ``stop_name``, ``in_degree``, ``out_degree``,
            ``degree_centrality``, ``betweenness_centrality``.
        betweenness_approximate: True if betweenness was estimated from a
            sample of source stops because the network is large.
        betweenness_sample_size: The number of sampled source stops, or
            ``None`` when betweenness is exact.
    """

    table: pd.DataFrame
    betweenness_approximate: bool
    betweenness_sample_size: int | None


@dataclass(frozen=True)
class Route:
    """The fastest scheduled route between two nodes.

    Attributes:
        stop_ids: Nodes along the route, from start to end.
        stop_names: Their names, or ``None`` where the feed gives none.
        leg_travel_times_seconds: Median travel time of each edge on the route.
        travel_time_seconds: Their sum. It leaves out waiting and transfer time.
    """

    stop_ids: tuple[str, ...]
    stop_names: tuple[str | None, ...]
    leg_travel_times_seconds: tuple[float, ...]
    travel_time_seconds: float


def summarize_network(graph: nx.DiGraph) -> NetworkSummary:
    """Count nodes, edges and connected components."""
    _check_travel_times(graph)
    edges = graph.edges(data=True)
    return NetworkSummary(
        node_count=graph.number_of_nodes(),
        edge_count=graph.number_of_edges(),
        weakly_connected_components=nx.number_weakly_connected_components(graph),
        strongly_connected_components=nx.number_strongly_connected_components(graph),
        zero_travel_time_edges=sum(1 for *_, data in edges if data[TRAVEL_TIME] == 0),
        interpolated_edges=sum(1 for *_, data in edges if data["interpolated_trip_count"] > 0),
        merge_platforms=bool(graph.graph.get("merge_platforms", False)),
    )


def node_metrics(
    graph: nx.DiGraph,
    *,
    exact_limit: int = EXACT_BETWEENNESS_LIMIT,
    sample_size: int = BETWEENNESS_SAMPLE_SIZE,
    seed: int = 0,
) -> NodeMetrics:
    """Compute in- and out-degree, degree centrality and betweenness centrality.

    Betweenness uses the scheduled travel time as the length of each edge, so it
    counts the fastest routes, not the ones with the fewest stops. It is
    normalized to lie between 0 and 1. Computing it exactly takes time that
    grows quickly with network size. Networks with more than ``exact_limit``
    nodes therefore get an estimate from ``sample_size`` source stops, chosen
    with a fixed ``seed`` so results can be reproduced.
    """
    _check_travel_times(graph)
    node_count = graph.number_of_nodes()
    approximate = node_count > exact_limit
    sample = min(sample_size, node_count) if approximate else None
    betweenness = nx.betweenness_centrality(
        graph, k=sample, normalized=True, weight=TRAVEL_TIME, seed=seed if approximate else None
    )
    degree = nx.degree_centrality(graph) if node_count > 1 else dict.fromkeys(graph, 0.0)

    table = pd.DataFrame(
        {
            "stop_id": list(graph.nodes),
            "stop_name": [graph.nodes[node].get("stop_name") for node in graph.nodes],
            "in_degree": [graph.in_degree(node) for node in graph.nodes],
            "out_degree": [graph.out_degree(node) for node in graph.nodes],
            "degree_centrality": [degree[node] for node in graph.nodes],
            "betweenness_centrality": [betweenness[node] for node in graph.nodes],
        }
    )
    table = table.sort_values(
        ["betweenness_centrality", "stop_id"], ascending=[False, True], kind="stable", ignore_index=True
    )
    return NodeMetrics(table, approximate, sample)


def shortest_path(graph: nx.DiGraph, from_stop: str, to_stop: str) -> Route:
    """Find the fastest scheduled route between two stops.

    ``from_stop`` and ``to_stop`` may be node IDs or, when platforms are
    merged, the ID of any platform of a station.

    Raises:
        NetworkError: If a stop isn't in the feed or isn't served by any trip,
            or if no route connects the two stops in the direction of travel.
    """
    _check_travel_times(graph)
    source, target = _node_for(graph, from_stop), _node_for(graph, to_stop)
    try:
        path = nx.dijkstra_path(graph, source, target, weight=TRAVEL_TIME)
    except nx.NetworkXNoPath:
        raise NetworkError(
            f"No scheduled route leads from {from_stop} to {to_stop} in the direction "
            "of travel."
        ) from None
    legs = tuple(graph.edges[a, b][TRAVEL_TIME] for a, b in zip(path, path[1:]))
    return Route(
        stop_ids=tuple(path),
        stop_names=tuple(graph.nodes[node].get("stop_name") for node in path),
        leg_travel_times_seconds=legs,
        travel_time_seconds=float(sum(legs)),
    )


def _node_for(graph: nx.DiGraph, stop_id: str) -> str:
    if stop_id in graph:
        return stop_id
    node = graph.graph.get("stop_to_node", {}).get(stop_id)
    if node is None:
        raise NetworkError(f"Stop {stop_id!r} is not in the feed's stops.txt.")
    if node not in graph:
        raise NetworkError(f"Stop {stop_id!r} is in stops.txt but no trip serves it.")
    return node


def _check_travel_times(graph: nx.DiGraph) -> None:
    """Make sure every edge has a usable, non-negative travel time."""
    for from_node, to_node, data in graph.edges(data=True):
        value = data.get(TRAVEL_TIME)
        if value is None or not math.isfinite(value) or value < 0:
            raise NetworkError(
                f"Edge {from_node} -> {to_node} has no usable {TRAVEL_TIME} ({value!r}); "
                "travel times must be non-negative numbers."
            )
