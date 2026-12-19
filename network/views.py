"""Thin API layer: parse input, call exactly one service method, serialize output."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from network.pagination import paginated_response
from network.providers import get_edge_service, get_node_service, get_route_service
from network.repositories import HistoryFilter
from network.serializers import (
    EdgeCreateSerializer,
    EdgeSerializer,
    ErrorResponseSerializer,
    HistoryQuerySerializer,
    NodeCreateSerializer,
    NodeSerializer,
    PaginationQuerySerializer,
    RouteHistorySerializer,
    RouteRequestSerializer,
    RouteResponseSerializer,
)
from network.services import EdgeService, NodeService, RouteService


def _pagination(request: Request) -> tuple[int, int]:
    query = PaginationQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return query.validated_data["limit"], query.validated_data["offset"]


class NodeListCreateView(APIView):
    service_factory: Callable[[], NodeService] = staticmethod(get_node_service)

    @extend_schema(
        summary="Add a node",
        request=NodeCreateSerializer,
        responses={201: NodeSerializer, 400: ErrorResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        body = NodeCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        node = self.service_factory().create_node(body.validated_data["name"])
        return Response(NodeSerializer(node).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="List nodes",
        parameters=[PaginationQuerySerializer],
        responses={200: NodeSerializer(many=True), 400: ErrorResponseSerializer},
    )
    def get(self, request: Request) -> Response:
        limit, offset = _pagination(request)
        nodes, total = self.service_factory().list_nodes(limit, offset)
        return paginated_response(
            request, NodeSerializer(nodes, many=True).data, total=total, limit=limit, offset=offset
        )


class NodeDetailView(APIView):
    service_factory: Callable[[], NodeService] = staticmethod(get_node_service)

    @extend_schema(
        summary="Delete a node and all edges attached to it",
        responses={204: None, 404: ErrorResponseSerializer},
    )
    def delete(self, request: Request, pk: int) -> Response:
        self.service_factory().delete_node(pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EdgeListCreateView(APIView):
    service_factory: Callable[[], EdgeService] = staticmethod(get_edge_service)

    @extend_schema(
        summary="Add a directed edge",
        request=EdgeCreateSerializer,
        responses={201: EdgeSerializer, 400: ErrorResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        body = EdgeCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        edge = self.service_factory().create_edge(
            data["source"], data["destination"], data["latency"]
        )
        return Response(EdgeSerializer(edge).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="List edges",
        parameters=[PaginationQuerySerializer],
        responses={200: EdgeSerializer(many=True), 400: ErrorResponseSerializer},
    )
    def get(self, request: Request) -> Response:
        limit, offset = _pagination(request)
        edges, total = self.service_factory().list_edges(limit, offset)
        return paginated_response(
            request, EdgeSerializer(edges, many=True).data, total=total, limit=limit, offset=offset
        )


class EdgeDetailView(APIView):
    service_factory: Callable[[], EdgeService] = staticmethod(get_edge_service)

    @extend_schema(summary="Delete an edge", responses={204: None, 404: ErrorResponseSerializer})
    def delete(self, request: Request, pk: int) -> Response:
        self.service_factory().delete_edge(pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShortestRouteView(APIView):
    service_factory: Callable[[], RouteService] = staticmethod(get_route_service)

    @extend_schema(
        summary="Get the minimum-latency route (Dijkstra)",
        description=(
            "400 `NODE_NOT_FOUND` for unknown nodes (not recorded). "
            "404 `NO_PATH_EXISTS` when unreachable (recorded in history as `NO_PATH`)."
        ),
        request=RouteRequestSerializer,
        responses={
            200: RouteResponseSerializer,
            400: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
        },
    )
    def post(self, request: Request) -> Response:
        body = RouteRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        result = self.service_factory().find_shortest_route(
            body.validated_data["source"], body.validated_data["destination"]
        )
        return Response(
            RouteResponseSerializer(
                {"total_latency": result.total_latency, "path": result.path}
            ).data
        )


class RouteHistoryView(APIView):
    service_factory: Callable[[], RouteService] = staticmethod(get_route_service)

    @extend_schema(
        summary="Get route query history (newest first)",
        parameters=[HistoryQuerySerializer],
        responses={
            200: RouteHistorySerializer(many=True),
            400: ErrorResponseSerializer,
        },
    )
    def get(self, request: Request) -> Response:
        query = HistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params: dict[str, Any] = query.validated_data
        filters = HistoryFilter(
            source=params.get("source"),
            destination=params.get("destination"),
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
        )
        records, total = self.service_factory().get_history(
            filters, params["limit"], params["offset"]
        )
        return paginated_response(
            request,
            RouteHistorySerializer(records, many=True).data,
            total=total,
            limit=params["limit"],
            offset=params["offset"],
        )


class HealthView(APIView):
    @extend_schema(summary="Liveness and database check", responses={200: dict, 503: dict})
    def get(self, request: Request) -> Response:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return Response(
                {"status": "unavailable", "database": "down"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok", "database": "up"})
