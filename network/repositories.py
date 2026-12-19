"""Data-access layer: the only module (besides migrations) that talks to the ORM.

Repositories translate low-level database errors into domain exceptions so the
service layer never depends on database driver details.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db import IntegrityError, transaction

from network.exceptions import DuplicateEdgeError, DuplicateNodeError, NodeNotFoundError
from network.models import Edge, Node, RouteHistory

_PG_UNIQUE_VIOLATION = "23505"


class NodeRepository:
    def create(self, name: str) -> Node:
        try:
            with transaction.atomic():
                return Node.objects.create(name=name)
        except IntegrityError as exc:  # UNIQUE(name) is the source of truth
            raise DuplicateNodeError() from exc

    def get_by_names(self, names: Iterable[str]) -> dict[str, Node]:
        return {node.name: node for node in Node.objects.filter(name__in=set(names))}

    def list(self, limit: int, offset: int) -> tuple[list[Node], int]:
        queryset = Node.objects.order_by("id")
        return list(queryset[offset : offset + limit]), queryset.count()

    def delete_by_id(self, node_id: int) -> bool:
        """Delete a node; incident edges are cascaded in the same transaction."""
        deleted, _ = Node.objects.filter(pk=node_id).delete()
        return deleted > 0


class EdgeRepository:
    def create(self, source: Node, destination: Node, latency: Decimal) -> Edge:
        try:
            with transaction.atomic():
                return Edge.objects.create(source=source, destination=destination, latency=latency)
        except IntegrityError as exc:
            if getattr(exc.__cause__, "sqlstate", None) == _PG_UNIQUE_VIOLATION:
                raise DuplicateEdgeError() from exc
            # Foreign-key violation: an endpoint was deleted after we looked it up.
            raise NodeNotFoundError("Source or destination node no longer exists.") from exc

    def list(self, limit: int, offset: int) -> tuple[list[Edge], int]:
        queryset = Edge.objects.select_related("source", "destination").order_by("id")
        return list(queryset[offset : offset + limit]), queryset.count()

    def delete_by_id(self, edge_id: int) -> bool:
        deleted, _ = Edge.objects.filter(pk=edge_id).delete()
        return deleted > 0

    def iter_edge_triples(self) -> Iterator[tuple[str, str, Decimal]]:
        """Stream the whole graph with ONE query (no N+1): ``(source, destination, latency)``."""
        rows = Edge.objects.values_list("source__name", "destination__name", "latency")
        yield from rows.iterator(chunk_size=2000)


@dataclass(frozen=True, slots=True)
class HistoryFilter:
    source: str | None = None
    destination: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


class HistoryRepository:
    def add(
        self,
        *,
        source: str,
        destination: str,
        total_latency: Decimal | None,
        path: list[str] | None,
    ) -> RouteHistory:
        found = path is not None
        return RouteHistory.objects.create(
            source_name=source,
            destination_name=destination,
            status=RouteHistory.Status.FOUND if found else RouteHistory.Status.NO_PATH,
            total_latency=total_latency,
            path=path,
        )

    def search(
        self, filters: HistoryFilter, limit: int, offset: int
    ) -> tuple[list[RouteHistory], int]:
        queryset = RouteHistory.objects.all()
        if filters.source:
            queryset = queryset.filter(source_name=filters.source)
        if filters.destination:
            queryset = queryset.filter(destination_name=filters.destination)
        if filters.date_from:
            queryset = queryset.filter(created_at__gte=filters.date_from)
        if filters.date_to:
            queryset = queryset.filter(created_at__lte=filters.date_to)
        queryset = queryset.order_by("-created_at", "-id")
        return list(queryset[offset : offset + limit]), queryset.count()
