"""Micro-benchmark for the pure algorithm (no database).

Run with ``pytest tests/benchmarks -s`` to see the timings. The assertion bound is
deliberately generous: it guards against accidental complexity regressions, it is not
a performance claim.
"""

import random
import statistics
import time
from decimal import Decimal

import pytest

from network.graph.dijkstra import build_adjacency_list, shortest_path

pytestmark = pytest.mark.benchmark

SCENARIOS = [(1_000, 5_000), (10_000, 50_000), (50_000, 250_000)]


@pytest.mark.parametrize(("nodes", "edges"), SCENARIOS)
def test_dijkstra_benchmark(nodes, edges):
    rng = random.Random(2026)
    triples = {(f"n{rng.randrange(nodes)}", f"n{rng.randrange(nodes)}") for _ in range(edges)}
    weighted = [(s, d, Decimal(rng.randint(1, 1000)) / 10) for s, d in triples if s != d]
    # Guarantee reachability along a backbone so that the full graph gets explored.
    weighted += [(f"n{i}", f"n{i + 1}", Decimal(5000)) for i in range(nodes - 1)]

    start = time.perf_counter()
    graph = build_adjacency_list(weighted)
    build_seconds = time.perf_counter() - start

    timings = []
    for _ in range(5):
        start = time.perf_counter()
        result = shortest_path(graph, "n0", f"n{nodes - 1}")
        timings.append(time.perf_counter() - start)
    assert result is not None

    print(
        f"\n[benchmark] V={nodes:>6} E={len(weighted):>7} "
        f"build={build_seconds * 1000:8.1f} ms  "
        f"dijkstra median={statistics.median(timings) * 1000:8.1f} ms "
        f"(min={min(timings) * 1000:.1f}, max={max(timings) * 1000:.1f})"
    )
    assert statistics.median(timings) < 10.0
