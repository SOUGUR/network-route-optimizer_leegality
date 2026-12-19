from __future__ import annotations

from collections.abc import Callable

import pytest
from rest_framework.test import APIClient


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def make_graph(client: APIClient) -> Callable[..., None]:
    """Create nodes and directed edges through the public API.

    Usage: ``make_graph(["A", "B"], [("A", "B", 1.5)])``
    """

    def _make(nodes: list[str], edges: list[tuple[str, str, float]] | None = None) -> None:
        for name in nodes:
            assert client.post("/nodes", {"name": name}).status_code == 201
        for source, destination, latency in edges or []:
            response = client.post(
                "/edges", {"source": source, "destination": destination, "latency": latency}
            )
            assert response.status_code == 201, response.content

    return _make
