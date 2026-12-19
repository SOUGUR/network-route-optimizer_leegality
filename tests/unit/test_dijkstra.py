from __future__ import annotations

import random
from decimal import Decimal

import pytest

from network.graph.dijkstra import InvalidWeightError, build_adjacency_list, shortest_path


def g(*edges: tuple[str, str, str]) -> dict[str, list[tuple[str, Decimal]]]:
    return build_adjacency_list((s, d, Decimal(w)) for s, d, w in edges)


def test_direct_connection():
    result = shortest_path(g(("A", "B", "5")), "A", "B")
    assert result is not None
    assert result.path == ("A", "B")
    assert result.total_latency == Decimal(5)


def test_selects_cheapest_of_multiple_routes():
    graph = g(
        ("A", "D", "30"), ("A", "B", "12.5"), ("B", "D", "10.9"), ("A", "C", "5"), ("C", "D", "40")
    )
    result = shortest_path(graph, "A", "D")
    assert result is not None
    assert result.path == ("A", "B", "D")
    assert result.total_latency == Decimal("23.4")


def test_more_hops_can_be_cheaper_than_fewer_hops():
    graph = g(("A", "Z", "100"), ("A", "B", "1"), ("B", "C", "1"), ("C", "Z", "1"))
    result = shortest_path(graph, "A", "Z")
    assert result is not None
    assert result.path == ("A", "B", "C", "Z")


def test_disconnected_graph_returns_none():
    graph = g(("A", "B", "1"), ("C", "D", "1"))
    assert shortest_path(graph, "A", "D") is None


def test_edges_are_directed():
    assert shortest_path(g(("A", "B", "1")), "B", "A") is None


def test_source_equals_destination():
    result = shortest_path(g(("A", "B", "1")), "A", "A")
    assert result is not None
    assert result.path == ("A",)
    assert result.total_latency == Decimal(0)


def test_isolated_nodes_missing_from_graph_are_handled():
    assert shortest_path({}, "X", "Y") is None
    assert shortest_path({}, "X", "X") is not None


def test_equal_cost_paths_pick_lexicographically_smallest_predecessor():
    graph = g(("S", "B", "1"), ("S", "A", "1"), ("B", "T", "1"), ("A", "T", "1"))
    result = shortest_path(graph, "S", "T")
    assert result is not None
    assert result.path == ("S", "A", "T")


def test_equal_cost_result_is_independent_of_insertion_order():
    edges = [
        ("S", "B", "1"),
        ("S", "A", "1"),
        ("B", "T", "1"),
        ("A", "T", "1"),
        ("S", "C", "1"),
        ("C", "T", "1"),
    ]
    expected = shortest_path(g(*edges), "S", "T")
    rng = random.Random(7)
    for _ in range(20):
        shuffled = edges[:]
        rng.shuffle(shuffled)
        assert shortest_path(g(*shuffled), "S", "T") == expected


def test_decimal_arithmetic_has_no_float_drift():
    graph = g(("A", "B", "0.1"), ("B", "C", "0.2"))
    result = shortest_path(graph, "A", "C")
    assert result is not None
    assert result.total_latency == Decimal("0.3")


@pytest.mark.parametrize("weight", ["0", "-1", "NaN", "Infinity"])
def test_invalid_weights_rejected_when_building(weight):
    with pytest.raises(InvalidWeightError):
        g(("A", "B", weight))


def test_invalid_weights_rejected_in_raw_graph():
    with pytest.raises(InvalidWeightError):
        shortest_path({"A": [("B", Decimal(-3))]}, "A", "B")


def test_large_chain_graph():
    n = 20_000
    graph = build_adjacency_list((f"n{i}", f"n{i + 1}", Decimal(1)) for i in range(n))
    result = shortest_path(graph, "n0", f"n{n}")
    assert result is not None
    assert result.total_latency == Decimal(n)
    assert len(result.path) == n + 1


def test_large_random_graph_matches_bellman_ford_reference():
    rng = random.Random(42)
    n = 300
    edges = {(f"v{rng.randrange(n)}", f"v{rng.randrange(n)}") for _ in range(1500)}
    triples = [(s, d, Decimal(rng.randint(1, 50))) for s, d in edges if s != d]
    graph = build_adjacency_list(triples)

    dist = {"v0": Decimal(0)}
    for _ in range(n):  # reference: Bellman-Ford
        for s, d, w in triples:
            if s in dist and dist[s] + w < dist.get(d, Decimal("Infinity")):
                dist[d] = dist[s] + w
    for target in (f"v{i}" for i in range(n)):
        result = shortest_path(graph, "v0", target)
        if target in dist:
            assert result is not None
            assert result.total_latency == dist[target]
        else:
            assert result is None
