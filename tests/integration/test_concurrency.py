"""Concurrency tests. They use real threads and real connections, so they need
``transaction=True`` (no wrapping test transaction) and clean up after themselves."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection
from rest_framework.test import APIClient

from network.models import Edge, Node, RouteHistory

pytestmark = pytest.mark.django_db(transaction=True)

THREADS = 8


def run_in_threads(fn, count=THREADS):
    def wrapper(index):
        try:
            return fn(index)
        finally:
            connection.close()  # each thread owns its connection

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(wrapper, range(count)))


def test_concurrent_creation_of_same_node_yields_one_winner():
    statuses = run_in_threads(
        lambda _: APIClient().post("/nodes", {"name": "Contended"}).status_code
    )
    assert sorted(statuses) == [201] + [400] * (THREADS - 1)
    assert Node.objects.filter(name="Contended").count() == 1


def test_concurrent_creation_of_same_edge_yields_one_winner():
    Node.objects.bulk_create([Node(name="A"), Node(name="B")])
    payload = {"source": "A", "destination": "B", "latency": 1.5}
    statuses = run_in_threads(lambda _: APIClient().post("/edges", payload).status_code)
    assert sorted(statuses) == [201] + [400] * (THREADS - 1)
    assert Edge.objects.count() == 1


def test_route_queries_stay_valid_while_graph_is_modified():
    client = APIClient()
    for name in ("S", "M", "T"):
        client.post("/nodes", {"name": name})
    client.post("/edges", {"source": "S", "destination": "T", "latency": 100})

    def worker(index):
        c = APIClient()
        if index % 2 == 0:  # writers toggle a cheaper route
            c.post("/edges", {"source": "S", "destination": "M", "latency": 1})
            c.post("/edges", {"source": "M", "destination": "T", "latency": 1})
            return None
        return c.post("/routes/shortest", {"source": "S", "destination": "T"})

    results = [r for r in run_in_threads(worker) if r is not None]
    for response in results:
        assert response.status_code == 200
        body = response.json()
        # Every answer must correspond to a consistent graph state: either the
        # direct edge (100) or the two-hop route (2). Never a mix.
        assert (body["total_latency"], tuple(body["path"])) in {
            (100, ("S", "T")),
            (2, ("S", "M", "T")),
        }
    assert RouteHistory.objects.count() == len(results)
