"""Composition root: the single place where services are wired to repositories.

Views receive these factories as class attributes, so tests (or other callers) can
inject alternatives with ``View.as_view(service_factory=...)``.
"""

from network.repositories import EdgeRepository, HistoryRepository, NodeRepository
from network.services import EdgeService, NodeService, RouteService


def get_node_service() -> NodeService:
    return NodeService(NodeRepository())


def get_edge_service() -> EdgeService:
    return EdgeService(NodeRepository(), EdgeRepository())


def get_route_service() -> RouteService:
    return RouteService(NodeRepository(), EdgeRepository(), HistoryRepository())
