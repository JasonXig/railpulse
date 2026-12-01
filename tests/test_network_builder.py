"""Tests for building the stop-to-stop network.

The expected travel times are worked out by hand from the sample feed; see
data/sample/README.md for its trips.
"""

import networkx as nx
import pytest
from feed_edits import add_row, edit, with_tables

from railpulse.data_loader import load_feed
from railpulse.errors import FeedValidationError
from railpulse.network_builder import TRAVEL_TIME, build_network

SAMPLE_EDGES = {
    ("0100", "0200"),
    ("0200", "0300"),
    ("0300", "0400"),  # local trips 101, 102 and express trip 201
    ("0400", "0300"),
    ("0300", "0200"),
    ("0200", "0100"),
    ("0100", "0300"),  # express trip 201 only: one way
    ("0300", "0500"),
    ("0500", "0300"),
}


@pytest.fixture
def feed(sample_feed_dir):
    return load_feed(sample_feed_dir)


@pytest.fixture
def network(feed):
    return build_network(feed)


@pytest.fixture
def platform_feed(feed):
    """The sample with Cedar Park split into two platforms of station S300.

    Trip 151 (towards Alderbrook Junction) uses the new platform 0301.
    """
    stops = feed.stops.assign(location_type="0", parent_station=None)
    stops = edit(stops, 2, parent_station="S300")
    stops = add_row(stops, stop_id="0301", stop_name="Cedar Park platform 2",
                    stop_lat="40.0601", stop_lon="-99.9501", location_type="0",
                    parent_station="S300")
    stops = add_row(stops, stop_id="S300", stop_name="Cedar Park station",
                    stop_lat="40.0600", stop_lon="-99.9500", location_type="1")
    trip_151_at_cedar_park = 8
    stop_times = edit(feed.stop_times, trip_151_at_cedar_park, stop_id="0301")
    return with_tables(feed, stops=stops, stop_times=stop_times)


def edge(network, from_stop, to_stop):
    return network.edges[from_stop, to_stop]


class TestStructure:
    def test_nodes_are_the_served_stops(self, network):
        assert sorted(network.nodes) == ["0100", "0200", "0300", "0400", "0500"]

    def test_consecutive_stops_create_directed_edges(self, network):
        assert set(network.edges) == SAMPLE_EDGES

    def test_reverse_direction_is_not_invented(self, network):
        # The express runs 0100 -> 0300 only.
        assert network.has_edge("0100", "0300")
        assert not network.has_edge("0300", "0100")

    def test_stops_are_ordered_by_stop_sequence_not_file_order(self, network):
        # Trip 151's rows are shuffled in the file; by stop_sequence it runs
        # 0400 -> 0300 -> 0200 -> 0100.
        assert "151" in edge(network, "0400", "0300")["trip_ids"]
        assert "151" not in edge(network, "0300", "0400")["trip_ids"]

    def test_gaps_in_stop_sequence_still_connect_consecutive_stops(self, network):
        # Trip 201 uses stop_sequence 10, 30, 40.
        assert edge(network, "0100", "0300")["trip_ids"] == ("201",)
        assert "201" in edge(network, "0300", "0400")["trip_ids"]

    def test_unserved_stops_are_not_nodes(self, feed):
        stops = add_row(feed.stops, stop_id="0900", stop_name="Unused", stop_lat="40", stop_lon="-100")
        network = build_network(with_tables(feed, stops=stops))

        assert "0900" not in network
        assert network.graph["stop_to_node"]["0900"] == "0900"

    def test_node_attributes(self, network):
        assert network.nodes["0300"] == {
            "stop_name": "Cedar Park",
            "stop_lat": 40.06,
            "stop_lon": -99.95,
            "stop_ids": ("0300",),
        }

    def test_missing_coordinates_become_none(self, feed):
        stops = feed.stops.drop(columns=["stop_lat", "stop_lon"])
        node = build_network(with_tables(feed, stops=stops)).nodes["0100"]
        assert node["stop_lat"] is None and node["stop_lon"] is None

    def test_graph_attributes(self, network, feed):
        assert network.graph["source"] == str(feed.source)
        assert network.graph["merge_platforms"] is True
        assert network.graph["interpolated_stop_times"] == 1
        assert network.graph["same_node_pairs_skipped"] == 0


class TestRepeatedEdges:
    def test_repeated_edges_aggregate_rather_than_overwrite(self, network):
        shared = edge(network, "0300", "0400")

        assert shared["trip_count"] == 3
        assert shared["trip_ids"] == ("101", "102", "201")
        assert shared["route_ids"] == ("01", "02")
        assert shared["from_stop_id"] == "0300" and shared["to_stop_id"] == "0400"

    def test_travel_time_is_the_median_over_trips(self, network):
        shared = edge(network, "0300", "0400")  # 13, 14 and 12 minutes

        assert shared[TRAVEL_TIME] == 780.0
        assert shared["min_travel_time_seconds"] == 720.0
        assert shared["max_travel_time_seconds"] == 840.0

    def test_median_of_an_even_number_of_trips(self, network):
        assert edge(network, "0100", "0200")[TRAVEL_TIME] == 660.0  # 10 and 12 minutes

    def test_median_is_not_pulled_by_one_slow_trip(self, feed):
        # Trip 102 now takes 20 minutes from 0300 to 0400 instead of 14: the
        # times are 13, 20 and 12 minutes, so the median is 13 but the mean is 15.
        trip_102_last = 7
        stop_times = edit(feed.stop_times, trip_102_last, arrival_time="09:45:00",
                          departure_time="09:45:00")
        shared = edge(build_network(with_tables(feed, stop_times=stop_times)), "0300", "0400")

        assert shared[TRAVEL_TIME] == 780.0
        assert shared["max_travel_time_seconds"] == 1200.0

    def test_trip_count_counts_trips_not_passes(self, feed):
        # Trip 101 continues 0400 -> 0300 -> 0400, passing 0300 -> 0400 twice.
        stop_times = add_row(feed.stop_times, trip_id="101", arrival_time="08:50:00",
                             departure_time="08:50:00", stop_id="0300", stop_sequence="5",
                             timepoint="1")
        stop_times = add_row(stop_times, trip_id="101", arrival_time="09:10:00",
                             departure_time="09:10:00", stop_id="0400", stop_sequence="6",
                             timepoint="1")
        shared = edge(build_network(with_tables(feed, stop_times=stop_times)), "0300", "0400")

        assert shared["trip_count"] == 3
        assert shared["trip_ids"] == ("101", "102", "201")
        assert shared["max_travel_time_seconds"] == 1200.0  # the second pass, 08:50 -> 09:10

    def test_travel_time_runs_from_departure_to_next_arrival(self, network):
        # Trip 151 departs 0200 at 17:27 after arriving at 17:26, and reaches
        # 0100 at 17:36: 9 minutes, not 10.
        assert edge(network, "0200", "0100")[TRAVEL_TIME] == 540.0

    def test_travel_times_continue_past_midnight(self, network):
        # Express trip 201: 24:40 -> 24:58.
        assert edge(network, "0100", "0300")[TRAVEL_TIME] == 1080.0

    def test_aggregation_is_deterministic(self, feed):
        shuffled = feed.stop_times.sample(frac=1, random_state=7).reset_index(drop=True)
        first = build_network(feed)
        second = build_network(with_tables(feed, stop_times=shuffled))

        assert list(first.nodes(data=True)) == list(second.nodes(data=True))
        assert list(first.edges(data=True)) == list(second.edges(data=True))


class TestMissingTimes:
    def test_untimed_stop_is_interpolated_by_stop_count(self, network):
        # Trip 102 leaves 0100 at 09:00 and reaches 0300 at 09:24, with no
        # times at 0200 in between, so 0200 is taken as 09:12.
        assert edge(network, "0100", "0200")["max_travel_time_seconds"] == 720.0
        assert edge(network, "0100", "0200")["interpolated_trip_count"] == 1
        assert edge(network, "0200", "0300")["interpolated_trip_count"] == 1
        assert edge(network, "0300", "0400")["interpolated_trip_count"] == 0

    def test_several_untimed_stops_share_the_time_evenly(self, feed):
        # Only trip 101, with 0200 and 0300 untimed: 08:00 -> 08:37 over three
        # hops is 740 seconds per hop.
        stop_times = feed.stop_times[feed.stop_times["trip_id"] == "101"]
        for position in (1, 2):
            stop_times = edit(stop_times, position, arrival_time=None, departure_time=None, timepoint="0")
        trips = feed.trips[feed.trips["trip_id"] == "101"]
        network = build_network(with_tables(feed, stop_times=stop_times, trips=trips))

        assert [network.edges[e][TRAVEL_TIME] for e in network.edges] == [740.0, 740.0, 740.0]
        assert network.graph["interpolated_stop_times"] == 2

    def test_a_single_given_time_is_used_for_both(self, feed):
        # Trip 101's first stop has no departure_time; its arrival (08:00) is used.
        stop_times = edit(feed.stop_times, 0, departure_time=None, timepoint="0")
        network = build_network(with_tables(feed, stop_times=stop_times))
        assert edge(network, "0100", "0200")["min_travel_time_seconds"] == 600.0


class TestPlatforms:
    def test_platforms_are_merged_into_their_station(self, platform_feed):
        network = build_network(platform_feed)

        assert "S300" in network
        assert "0300" not in network and "0301" not in network
        assert network.nodes["S300"]["stop_ids"] == ("0300", "0301")
        assert network.nodes["S300"]["stop_name"] == "Cedar Park station"
        assert network.graph["stop_to_node"]["0301"] == "S300"
        assert "151" in edge(network, "0400", "S300")["trip_ids"]
        assert "101" in edge(network, "S300", "0400")["trip_ids"]

    def test_stops_without_a_parent_stay_their_own_node(self, platform_feed):
        assert "0100" in build_network(platform_feed)

    def test_stop_level_keeps_platforms_apart(self, platform_feed):
        network = build_network(platform_feed, merge_platforms=False)

        assert {"0300", "0301"} <= set(network.nodes)
        assert "S300" not in network
        assert network.graph["merge_platforms"] is False

    def test_consecutive_stops_at_one_station_add_no_edge(self, platform_feed):
        # Trip 302 ends at 0300; add a move to platform 0301 of the same station.
        stop_times = add_row(platform_feed.stop_times, trip_id="302", arrival_time="09:15:00",
                             departure_time="09:15:00", stop_id="0301", stop_sequence="3", timepoint="1")
        network = build_network(with_tables(platform_feed, stop_times=stop_times))

        assert nx.number_of_selfloops(network) == 0
        assert network.graph["same_node_pairs_skipped"] == 1


class TestValidation:
    def test_invalid_feed_is_rejected(self, feed):
        stop_times = edit(feed.stop_times, 2, stop_id="9999")
        with pytest.raises(FeedValidationError, match="unknown|not in stops.txt"):
            build_network(with_tables(feed, stop_times=stop_times))

    def test_warnings_do_not_stop_the_build(self, feed):
        routes = add_row(feed.routes, route_id="04", route_type="2")
        assert build_network(with_tables(feed, routes=routes)).number_of_edges() == len(SAMPLE_EDGES)
