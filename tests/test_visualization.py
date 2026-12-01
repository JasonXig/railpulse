"""Tests for the figures: files are written, layouts fall back, nothing warns.

pytest turns warnings into errors (see pyproject.toml), so a matplotlib
warning during drawing fails these tests too.
"""

import networkx as nx
import pytest
from feed_edits import with_tables

from railpulse import visualization
from railpulse.data_loader import load_feed
from railpulse.network_builder import build_network
from railpulse.network_metrics import node_metrics
from railpulse.visualization import (
    _positions,
    plot_centrality_ranking,
    plot_network,
    stop_label,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def feed(sample_feed_dir):
    return load_feed(sample_feed_dir)


@pytest.fixture
def network(feed):
    return build_network(feed)


def assert_png(path):
    assert path.read_bytes().startswith(PNG_SIGNATURE)


def test_network_figure_is_written(network, tmp_path):
    path = plot_network(network, node_metrics(network), tmp_path / "figures" / "network.png")
    assert path == tmp_path / "figures" / "network.png"
    assert_png(path)


def test_ranking_figure_is_written(network, tmp_path):
    assert_png(plot_centrality_ranking(node_metrics(network), tmp_path / "ranking.png"))


def test_stops_are_placed_at_their_coordinates(network):
    positions, geographic = _positions(network)
    assert geographic is True
    assert positions["0300"] == (-99.95, 40.06)  # (longitude, latitude)


def test_layout_is_used_without_coordinates(feed, tmp_path):
    stops = feed.stops.drop(columns=["stop_lat", "stop_lon"])
    network = build_network(with_tables(feed, stops=stops))

    first, geographic = _positions(network)
    second, _ = _positions(network)
    assert geographic is False
    assert first == second  # fixed seed
    assert_png(plot_network(network, node_metrics(network), tmp_path / "network.png"))


def test_ranking_without_any_nonzero_stop(tmp_path):
    graph = nx.DiGraph(merge_platforms=False)
    graph.add_node("A", stop_name="A", stop_lat=None, stop_lon=None, stop_ids=("A",))
    graph.add_node("B", stop_name="B", stop_lat=None, stop_lon=None, stop_ids=("B",))
    graph.add_edge("A", "B", scheduled_travel_time_seconds=60.0, trip_count=1,
                   interpolated_trip_count=0)

    metrics = node_metrics(graph)
    assert (metrics.table["betweenness_centrality"] == 0).all()
    assert_png(plot_centrality_ranking(metrics, tmp_path / "ranking.png"))
    assert_png(plot_network(graph, metrics, tmp_path / "network.png"))


@pytest.mark.parametrize("draw", ["network", "ranking"])
def test_credit_is_the_last_subtitle_line(network, tmp_path, monkeypatch, draw):
    subtitles = []
    monkeypatch.setattr(
        visualization, "_titles", lambda figure, axes, title, subtitle: subtitles.append(subtitle)
    )
    metrics = node_metrics(network)
    credit = "Data: Example Railway GTFS feed, downloaded 2026-01-01."
    if draw == "network":
        plot_network(network, metrics, tmp_path / "n.png", credit=credit)
    else:
        plot_centrality_ranking(metrics, tmp_path / "r.png", credit=credit)

    assert subtitles[0].splitlines()[-1] == credit


def test_stop_label():
    assert stop_label("Cedar Park", "0300") == "Cedar Park (0300)"
    assert stop_label(None, "0300") == "0300"
