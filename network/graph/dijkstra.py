"""Pure Dijkstra implementation. No Django or database imports live here.

Graph representation: adjacency list ``{node: [(neighbour, latency), ...]}``.

Determinism rule for equal-cost paths: for every node the predecessor with the
lexicographically smallest name wins among all predecessors that lie on some
minimum-latency path. The result therefore never depends on insertion order.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

Weight = Decimal
AdjacencyList = Mapping[str, Sequence[tuple[str, Weight]]]


class InvalidWeightError(ValueError):
    """Raised when an edge weight is not a finite, strictly positive number."""


@dataclass(frozen=True, slots=True)
class ShortestPathResult:
    total_latency: Decimal
    path: tuple[str, ...]


def _validate_weight(weight: Decimal, source: str, destination: str) -> None:
    if not weight.is_finite() or weight <= 0:
        raise InvalidWeightError(
            f"Edge {source!r} -> {destination!r} has invalid weight {weight}; "
            "weights must be finite and strictly positive."
        )


def build_adjacency_list(
    edges: Iterable[tuple[str, str, Decimal]],
) -> dict[str, list[tuple[str, Decimal]]]:
    """Build a directed adjacency list from ``(source, destination, latency)`` triples."""
    graph: dict[str, list[tuple[str, Decimal]]] = {}
    for source, destination, latency in edges:
        _validate_weight(latency, source, destination)
        graph.setdefault(source, []).append((destination, latency))
    return graph


def shortest_path(graph: AdjacencyList, source: str, destination: str) -> ShortestPathResult | None:
    """Return the minimum-latency path or ``None`` when ``destination`` is unreachable.

    Time O((V + E) log V), space O(V + E). Nodes without outgoing edges need not be
    keys of ``graph``. Raises ``InvalidWeightError`` if a relaxed edge has a
    non-positive or non-finite weight (Dijkstra's precondition).
    """
    if source == destination:
        return ShortestPathResult(Decimal(0), (source,))

    distance: dict[str, Decimal] = {source: Decimal(0)}
    predecessor: dict[str, str] = {}
    settled: set[str] = set()
    heap: list[tuple[Decimal, str]] = [(Decimal(0), source)]

    while heap:
        current_distance, node = heapq.heappop(heap)
        if node in settled:
            continue  # stale heap entry
        settled.add(node)
        if node == destination:
            return ShortestPathResult(current_distance, _rebuild_path(predecessor, source, node))

        for neighbour, weight in graph.get(node, ()):
            _validate_weight(weight, node, neighbour)
            if neighbour in settled:
                continue
            candidate = current_distance + weight
            known = distance.get(neighbour)
            if known is None or candidate < known:
                distance[neighbour] = candidate
                predecessor[neighbour] = node
                heapq.heappush(heap, (candidate, neighbour))
            elif candidate == known and node < predecessor[neighbour]:
                predecessor[neighbour] = node  # deterministic tie-break, same distance

    return None


def _rebuild_path(predecessor: Mapping[str, str], source: str, destination: str) -> tuple[str, ...]:
    path = [destination]
    while path[-1] != source:
        path.append(predecessor[path[-1]])
    path.reverse()
    return tuple(path)
