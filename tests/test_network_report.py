"""Tests for the network report: tables, files and the terminal text."""

import json
from dataclasses import replace

import pandas as pd
import pytest

from railpulse.data_loader import load_feed
from railpulse.network_builder import TRAVEL_TIME, build_network
from railpulse.network_metrics import node_metrics, shortest_path, summarize_network
from railpulse.network_report import (
    STRUCTURE_NOTE,
    edges_table,
    format_network_report,
    write_network_outputs,
)


@pytest.fixture
def network(sample_feed_dir):
    return build_network(load_feed(sample_feed_dir))


@pytest.fixture
def analysis(network):
    return network, summarize_network(network), node_metrics(network)


def test_edges_table_has_one_row_per_edge(network):
    table = edges_table(network)

    assert len(table) == 9
    assert list(table[["from_stop_id", "to_stop_id"]].itertuples(index=False, name=None))[:2] == [
        ("0100", "0200"),
        ("0100", "0300"),
    ]
    shared = table[(table["from_stop_id"] == "0300") & (table["to_stop_id"] == "0400")].iloc[0]
    assert shared["route_ids"] == "01;02"
    assert shared["trip_count"] == 3
    assert shared[TRAVEL_TIME] == 780.0


def test_outputs_are_written(analysis, tmp_path):
    outputs = write_network_outputs(*analysis, tmp_path)

    assert [path.relative_to(tmp_path).as_posix() for path in outputs.paths()] == [
        "reports/network_nodes.csv",
        "reports/network_edges.csv",
        "reports/network_summary.json",
        "figures/network_overview.png",
        "figures/centrality_ranking.png",
    ]
    nodes = pd.read_csv(outputs.nodes_csv, dtype={"stop_id": str})
    assert nodes["stop_id"].tolist()[:2] == ["0300", "0200"]  # leading zeros kept

    document = json.loads(outputs.summary_json.read_text(encoding="utf-8"))
    assert document["summary"]["node_count"] == 5
    assert document["credit"] is None
    assert document["betweenness"] == {
        "weight": TRAVEL_TIME, "normalized": True, "approximate": False, "sample_size": None,
    }


def test_tables_and_summary_are_reproducible(analysis, tmp_path):
    first = write_network_outputs(*analysis, tmp_path / "first")
    second = write_network_outputs(*analysis, tmp_path / "second")

    for name in ("nodes_csv", "edges_csv", "summary_json"):
        assert getattr(first, name).read_bytes() == getattr(second, name).read_bytes(), name


def test_report_text(analysis):
    network, summary, metrics = analysis
    text = format_network_report(network, summary, metrics, route=shortest_path(network, "0100", "0400"))
    unwrapped = " ".join(text.split())

    assert text.splitlines()[0] == "RailPulse network analysis"
    assert "Directed edges 9" in unwrapped
    assert "1 Cedar Park (0300) 0.833 4 3" in unwrapped
    assert "Fastest scheduled route: 31 min" in text
    assert "-> Cedar Park (0300)  (+18 min)" in text
    assert " ".join(STRUCTURE_NOTE.split()) in unwrapped
    assert "1 stop time has no scheduled time" in unwrapped


def test_report_mentions_sampled_betweenness(analysis):
    network, summary, metrics = analysis
    sampled = replace(metrics, betweenness_approximate=True, betweenness_sample_size=500)
    text = " ".join(format_network_report(network, summary, sampled).split())
    assert "estimated from 500 sampled source stops" in text


def test_report_limits_the_ranking(analysis):
    text = format_network_report(*analysis, top=2)
    assert "Top 2 stops by betweenness centrality" in text
    assert "Dunmore Hill" not in text
