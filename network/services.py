"""Business logic. Services receive their repositories through the constructor (DI)."""

from __future__ import annotations

from decimal import Decimal

from network.exceptions import (
    EdgeNotFoundError,
    NodeNotFoundError,
    NoPathExistsError,
    SelfLoopNotAllowedError,
)
from network.graph.dijkstra import ShortestPathResult, build_adjacency_list, shortest_path
from network.models import Edge, Node, RouteHistory
from network.repositories import EdgeRepository, HistoryFilter, HistoryRepository, NodeRepository


class NodeService:
    def __init__(self, nodes: NodeRepository) -> None:
        self._nodes = nodes

    def create_node(self, name: str) -> Node:
        return self._nodes.create(name)

    def list_nodes(self, limit: int, offset: int) -> tuple[list[Node], int]:
        return self._nodes.list(limit, offset)

    def delete_node(self, node_id: int) -> None:
        if not self._nodes.delete_by_id(node_id):
            raise NodeNotFoundError(f"Node {node_id} does not exist.", http_status=404)


class EdgeService:
    def __init__(self, nodes: NodeRepository, edges: EdgeRepository) -> None:
        self._nodes = nodes
        self._edges = edges

    def create_edge(self, source: str, destination: str, latency: Decimal) -> Edge:
        if source == destination:
            raise SelfLoopNotAllowedError()
        found = self._nodes.get_by_names([source, destination])
        if source not in found:
            raise NodeNotFoundError(f"Source node '{source}' does not exist.")
        if destination not in found:
            raise NodeNotFoundError(f"Destination node '{destination}' does not exist.")
        return self._edges.create(found[source], found[destination], latency)

    def list_edges(self, limit: int, offset: int) -> tuple[list[Edge], int]:
        return self._edges.list(limit, offset)

    def delete_edge(self, edge_id: int) -> None:
        if not self._edges.delete_by_id(edge_id):
            raise EdgeNotFoundError(f"Edge {edge_id} does not exist.")


class RouteService:
    def __init__(
        self, nodes: NodeRepository, edges: EdgeRepository, history: HistoryRepository
    ) -> None:
        self._nodes = nodes
        self._edges = edges
        self._history = history

    def find_shortest_route(self, source: str, destination: str) -> ShortestPathResult:
        """Compute and record a route query.

        Raises ``NodeNotFoundError`` (not recorded) or ``NoPathExistsError`` (recorded
        with status ``NO_PATH``).
        """
        found = self._nodes.get_by_names([source, destination])
        if source not in found:
            raise NodeNotFoundError(f"Source node '{source}' does not exist.")
        if destination not in found:
            raise NodeNotFoundError(f"Destination node '{destination}' does not exist.")

        graph = build_adjacency_list(self._edges.iter_edge_triples())
        result = shortest_path(graph, source, destination)

        if result is None:
            self._history.add(source=source, destination=destination, total_latency=None, path=None)
            raise NoPathExistsError(source, destination)

        self._history.add(
            source=source,
            destination=destination,
            total_latency=result.total_latency,
            path=list(result.path),
        )
        return result

    def get_history(
        self, filters: HistoryFilter, limit: int, offset: int
    ) -> tuple[list[RouteHistory], int]:
        return self._history.search(filters, limit, offset)
