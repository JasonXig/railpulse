"""Build a directed network of scheduled stop-to-stop service.

Each trip is put in order by ``stop_sequence`` and adds a directed edge for every
pair of consecutive stops. All trips that run between the same two nodes in the
same direction share one edge, whose attributes combine them; nothing is added
in the opposite direction unless a trip runs that way. The network describes
scheduled service, not physical track: an express trip that skips stations adds
an edge between the stations where it does stop.

By default, platforms are merged into their parent station, so a station whose
trains use a different platform in each direction is a single node. Every
modeling choice is explained in ``docs/assumptions.md``.
"""

from __future__ import annotations

import networkx as nx
import pandas as pd

from railpulse.data_loader import GTFSFeed
from railpulse.data_validation import validate_feed
from railpulse.time_utils import parse_gtfs_times

#: Edge attribute holding the scheduled travel time, used as the edge weight.
TRAVEL_TIME = "scheduled_travel_time_seconds"


def build_network(feed: GTFSFeed, *, merge_platforms: bool = True) -> nx.DiGraph:
    """Build the directed stop-to-stop network of a feed.

    The feed is validated first, because the network depends on valid
    references, stop orders and times.

    Args:
        feed: A loaded GTFS feed.
        merge_platforms: If true, a stop with a ``parent_station`` becomes that
            station. If false, every ``stop_id`` is its own node.

    Returns:
        A ``networkx.DiGraph`` whose node keys are stop IDs, which are station
        IDs where platforms were merged. Only stops that trips actually serve
        become nodes.

        Node attributes:

        - ``stop_name``; ``stop_lat`` and ``stop_lon`` as floats, or ``None``
          if the feed gives no usable coordinates;
        - ``stop_ids``: the served stop IDs the node stands for.

        Edge attributes:

        - ``from_stop_id`` and ``to_stop_id``;
        - ``route_ids`` and ``trip_ids``: sorted tuples of the routes and trips
          that run along the edge;
        - ``trip_count``: the number of those trips;
        - ``scheduled_travel_time_seconds``: the median, over those trips, of
          the time from departing the first node to arriving at the second;
        - ``min_travel_time_seconds`` and ``max_travel_time_seconds``;
        - ``interpolated_trip_count``: how many of the times involve a stop
          whose time was interpolated.

        Graph attributes (``graph.graph``):

        - ``source`` and ``merge_platforms``;
        - ``stop_to_node``: the node of every stop in ``stops.txt``, so that a
          platform's ID can be used to find its station;
        - ``interpolated_stop_times``: stop times that had no time and were
          interpolated;
        - ``same_node_pairs_skipped``: consecutive stops of a trip that map to
          the same node, such as two platforms of one station, and so add no
          edge.

    Raises:
        FeedValidationError: If the feed has validation errors.
    """
    validate_feed(feed).raise_for_errors()

    stop_to_node = _node_of_each_stop(feed.stops, merge_platforms)
    stop_times = _timed_stop_times(feed.stop_times)
    stop_times["node"] = stop_times["stop_id"].map(stop_to_node)
    route_of_trip = dict(zip(feed.trips["trip_id"], feed.trips["route_id"], strict=True))

    pairs = _consecutive_pairs(stop_times)
    same_node = pairs["from_node"] == pairs["to_node"]
    pairs = pairs[~same_node].assign(route_id=lambda frame: frame["trip_id"].map(route_of_trip))

    graph = nx.DiGraph(
        source=str(feed.source),
        merge_platforms=merge_platforms,
        stop_to_node=stop_to_node,
        interpolated_stop_times=int(stop_times["interpolated"].sum()),
        same_node_pairs_skipped=int(same_node.sum()),
    )
    _add_nodes(graph, feed.stops, stop_times)
    _add_edges(graph, pairs)
    return graph


def _node_of_each_stop(stops: pd.DataFrame, merge_platforms: bool) -> dict[str, str]:
    nodes = stops["stop_id"]
    if merge_platforms and "parent_station" in stops.columns:
        nodes = stops["parent_station"].fillna(stops["stop_id"])
    return dict(zip(stops["stop_id"], nodes, strict=True))


def _timed_stop_times(stop_times: pd.DataFrame) -> pd.DataFrame:
    """Stop times in trip order, with a time in seconds at every stop.

    A stop with only one of its two times arrives and leaves at that time. A
    stop with neither gets a time interpolated linearly by stop count between
    the departure from the previous timed stop and the arrival at the next one.
    Validation guarantees that every trip's first and last stops are timed.
    """
    frame = pd.DataFrame(
        {
            "trip_id": stop_times["trip_id"],
            "stop_id": stop_times["stop_id"],
            "stop_sequence": pd.to_numeric(stop_times["stop_sequence"]).astype("int64"),
            "arrival": parse_gtfs_times(stop_times["arrival_time"]).astype("float64"),
            "departure": parse_gtfs_times(stop_times["departure_time"]).astype("float64"),
        }
    )
    frame = frame.sort_values(["trip_id", "stop_sequence"], kind="stable", ignore_index=True)
    frame["arrival"] = frame["arrival"].fillna(frame["departure"])
    frame["departure"] = frame["departure"].fillna(frame["arrival"])

    untimed = frame["arrival"].isna()
    trip = frame["trip_id"]
    position = frame.groupby("trip_id").cumcount().astype("float64")
    timed_position = position.where(~untimed)
    previous_position = timed_position.groupby(trip).ffill()
    next_position = timed_position.groupby(trip).bfill()
    previous_departure = frame["departure"].groupby(trip).ffill()
    next_arrival = frame["arrival"].groupby(trip).bfill()
    fraction = (position - previous_position) / (next_position - previous_position)
    estimate = previous_departure + (next_arrival - previous_departure) * fraction

    frame.loc[untimed, "arrival"] = estimate[untimed]
    frame.loc[untimed, "departure"] = estimate[untimed]
    frame["interpolated"] = untimed
    if frame[["arrival", "departure"]].isna().any().any():
        raise AssertionError("a stop time is still untimed after interpolation")
    return frame


def _consecutive_pairs(stop_times: pd.DataFrame) -> pd.DataFrame:
    """One row per pair of consecutive stops within a trip."""
    following = stop_times.groupby("trip_id")[["node", "arrival", "interpolated"]].shift(-1)
    has_next = following["node"].notna()
    current, following = stop_times[has_next], following[has_next]
    return pd.DataFrame(
        {
            "trip_id": current["trip_id"],
            "from_node": current["node"],
            "to_node": following["node"],
            "travel_time": following["arrival"] - current["departure"],
            "interpolated": current["interpolated"] | following["interpolated"].astype(bool),
        }
    )


def _add_nodes(graph: nx.DiGraph, stops: pd.DataFrame, stop_times: pd.DataFrame) -> None:
    info = stops.set_index("stop_id")
    latitudes = _coordinates(info, "stop_lat")
    longitudes = _coordinates(info, "stop_lon")
    names = info["stop_name"] if "stop_name" in info.columns else pd.Series(dtype=object)
    members = stop_times.groupby("node")["stop_id"].agg(lambda ids: tuple(sorted(set(ids))))

    for node, stop_ids in members.items():
        name = names.get(node)
        graph.add_node(
            node,
            stop_name=None if pd.isna(name) else name,
            stop_lat=latitudes.get(node),
            stop_lon=longitudes.get(node),
            stop_ids=stop_ids,
        )


def _coordinates(info: pd.DataFrame, column: str) -> dict[str, float]:
    if column not in info.columns:
        return {}
    values = pd.to_numeric(info[column], errors="coerce").dropna()
    return {stop_id: float(value) for stop_id, value in values.items()}


def _add_edges(graph: nx.DiGraph, pairs: pd.DataFrame) -> None:
    grouped = pairs.groupby(["from_node", "to_node"], sort=True)
    stats = grouped.agg(
        trip_count=("trip_id", "nunique"),
        median=("travel_time", "median"),
        minimum=("travel_time", "min"),
        maximum=("travel_time", "max"),
        interpolated=("interpolated", "sum"),
    )
    route_ids = grouped["route_id"].agg(lambda ids: tuple(sorted(set(ids))))
    trip_ids = grouped["trip_id"].agg(lambda ids: tuple(sorted(set(ids))))

    for (from_node, to_node), row in stats.iterrows():
        graph.add_edge(
            from_node,
            to_node,
            from_stop_id=from_node,
            to_stop_id=to_node,
            route_ids=route_ids[(from_node, to_node)],
            trip_ids=trip_ids[(from_node, to_node)],
            trip_count=int(row["trip_count"]),
            **{TRAVEL_TIME: float(row["median"])},
            min_travel_time_seconds=float(row["minimum"]),
            max_travel_time_seconds=float(row["maximum"]),
            interpolated_trip_count=int(row["interpolated"]),
        )
