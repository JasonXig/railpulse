"""Tests for network summaries, centrality and weighted shortest paths.

Expected values are worked out by hand from the sample network (5 stops,
9 directed edges). Normalized directed betweenness divides by
(n - 1)(n - 2) = 12 ordered pairs of other stops.
"""

import networkx as nx
import pytest
from feed_edits import with_tables

from railpulse.data_loader import load_feed
from railpulse.errors import NetworkError, RailPulseError
from railpulse.network_builder import TRAVEL_TIME, build_network
from railpulse.network_metrics import node_metrics, shortest_path, summarize_network


@pytest.fixture
def feed(sample_feed_dir):
    return load_feed(sample_feed_dir)


@pytest.fixture
def network(feed):
    return build_network(feed)


def by_stop(metrics):
    return metrics.table.set_index("stop_id")


class TestSummary:
    def test_counts(self, network):
        summary = summarize_network(network)

        assert summary.node_count == 5
        assert summary.edge_count == 9
        assert summary.weakly_connected_components == 1
        assert summary.strongly_connected_components == 1
        assert summary.zero_travel_time_edges == 0
        assert summary.interpolated_edges == 2  # both edges next to trip 102's untimed stop
        assert summary.merge_platforms is True

    def test_one_way_service_splits_strong_components(self, feed):
        # Without trip 302, Elmstead Halt can be reached but not left.
        trips = feed.trips[feed.trips["trip_id"] != "302"]
        stop_times = feed.stop_times[feed.stop_times["trip_id"] != "302"]
        summary = summarize_network(build_network(with_tables(feed, trips=trips, stop_times=stop_times)))

        assert summary.weakly_connected_components == 1
        assert summary.strongly_connected_components == 2

    def test_zero_travel_time_edges_are_counted(self, network):
        network.edges["0300", "0500"][TRAVEL_TIME] = 0.0
        assert summarize_network(network).zero_travel_time_edges == 1


class TestNodeMetrics:
    def test_degrees(self, network):
        table = by_stop(node_metrics(network))

        assert table.loc["0300", "in_degree"] == 4  # from 0100, 0200, 0400, 0500
        assert table.loc["0300", "out_degree"] == 3  # to 0200, 0400, 0500
        assert table.loc["0300", "degree_centrality"] == pytest.approx(7 / 4)
        assert table.loc["0500", "degree_centrality"] == pytest.approx(2 / 4)

    def test_betweenness_uses_travel_time(self, network):
        table = by_stop(node_metrics(network))

        # Cedar Park lies on 10 of the 12 ordered pairs' fastest routes: the
        # express makes 0100 -> 0300 -> 0400 faster than calling at 0200.
        assert table.loc["0300", "betweenness_centrality"] == pytest.approx(10 / 12)
        assert table.loc["0200", "betweenness_centrality"] == pytest.approx(3 / 12)
        assert table.loc["0100", "betweenness_centrality"] == 0

    def test_betweenness_changes_with_travel_times(self, network):
        # Make the express slow: every route from 0100 to 0300, 0400 and 0500
        # now goes via Birch Lane, adding 3 pairs to its 3.
        network.edges["0100", "0300"][TRAVEL_TIME] = 5_000.0
        table = by_stop(node_metrics(network))
        assert table.loc["0200", "betweenness_centrality"] == pytest.approx(6 / 12)

    def test_table_is_sorted_by_betweenness_then_stop_id(self, network):
        metrics = node_metrics(network)

        assert list(metrics.table["stop_id"]) == ["0300", "0200", "0100", "0400", "0500"]
        assert list(metrics.table.columns) == [
            "stop_id", "stop_name", "in_degree", "out_degree",
            "degree_centrality", "betweenness_centrality",
        ]
        assert metrics.table.loc[0, "stop_name"] == "Cedar Park"

    def test_small_networks_are_exact(self, network):
        metrics = node_metrics(network)
        assert metrics.betweenness_approximate is False
        assert metrics.betweenness_sample_size is None

    def test_large_networks_are_sampled_reproducibly(self, network):
        first = node_metrics(network, exact_limit=3, sample_size=2, seed=1)
        second = node_metrics(network, exact_limit=3, sample_size=2, seed=1)

        assert first.betweenness_approximate is True
        assert first.betweenness_sample_size == 2
        assert first.table.equals(second.table)

    def test_sample_is_capped_at_the_node_count(self, network):
        metrics = node_metrics(network, exact_limit=3, sample_size=50)
        assert metrics.betweenness_sample_size == 5


class TestShortestPath:
    def test_fastest_route_takes_the_express(self, network):
        route = shortest_path(network, "0100", "0400")

        assert route.stop_ids == ("0100", "0300", "0400")
        assert route.stop_names == ("Alderbrook Junction", "Cedar Park", "Dunmore Hill")
        assert route.leg_travel_times_seconds == (1080.0, 780.0)
        assert route.travel_time_seconds == 1860.0

    def test_fastest_route_is_not_the_one_with_fewest_stops(self, network):
        # With a slow express, calling at every stop (3 edges) beats the
        # express (2 edges).
        network.edges["0100", "0300"][TRAVEL_TIME] = 5_000.0
        route = shortest_path(network, "0100", "0400")

        assert route.stop_ids == ("0100", "0200", "0300", "0400")
        assert route.travel_time_seconds == 660.0 + 720.0 + 780.0

    def test_route_follows_the_direction_of_travel(self, network):
        # Back from 0400 there is no express, so the route calls at every stop.
        route = shortest_path(network, "0400", "0100")
        assert route.stop_ids == ("0400", "0300", "0200", "0100")
        assert route.travel_time_seconds == 780.0 + 720.0 + 540.0

    def test_platform_ids_find_their_station(self, network):
        network.graph["stop_to_node"]["P1"] = "0100"
        assert shortest_path(network, "P1", "0400").stop_ids[0] == "0100"

    def test_same_start_and_end(self, network):
        route = shortest_path(network, "0300", "0300")
        assert route.stop_ids == ("0300",) and route.travel_time_seconds == 0.0

    def test_unknown_stop(self, network):
        with pytest.raises(NetworkError, match="'9999' is not in the feed"):
            shortest_path(network, "9999", "0100")

    def test_stop_without_service(self, network):
        network.graph["stop_to_node"]["0900"] = "0900"
        with pytest.raises(NetworkError, match="no trip serves it"):
            shortest_path(network, "0100", "0900")

    def test_no_route(self, feed):
        trips = feed.trips[feed.trips["trip_id"] != "302"]
        stop_times = feed.stop_times[feed.stop_times["trip_id"] != "302"]
        network = build_network(with_tables(feed, trips=trips, stop_times=stop_times))

        with pytest.raises(NetworkError, match="No scheduled route") as excinfo:
            shortest_path(network, "0500", "0100")
        assert isinstance(excinfo.value, RailPulseError)


class TestTravelTimeChecks:
    @pytest.mark.parametrize("value", [-60.0, float("nan"), None])
    def test_unusable_travel_times_are_rejected(self, network, value):
        network.edges["0300", "0500"][TRAVEL_TIME] = value
        for measure in (summarize_network, node_metrics):
            with pytest.raises(NetworkError, match="0300 -> 0500"):
                measure(network)
        with pytest.raises(NetworkError, match="0300 -> 0500"):
            shortest_path(network, "0100", "0400")

    def test_missing_travel_time_is_rejected(self):
        graph = nx.DiGraph()
        graph.add_edge("A", "B", interpolated_trip_count=0)
        with pytest.raises(NetworkError, match="A -> B"):
            summarize_network(graph)
