"""Integration tests against the real PostgreSQL schema (constraints, transactions)."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from network.exceptions import DuplicateEdgeError, DuplicateNodeError, NodeNotFoundError
from network.models import Edge, Node, RouteHistory
from network.repositories import EdgeRepository, HistoryRepository, NodeRepository
from network.services import EdgeService, NodeService, RouteService

pytestmark = pytest.mark.django_db


def two_nodes() -> tuple[Node, Node]:
    return Node.objects.create(name="A"), Node.objects.create(name="B")


# ------------------------------------------------------------------ constraints
def test_unique_node_name_enforced_by_database():
    Node.objects.create(name="A")
    with pytest.raises(IntegrityError), transaction.atomic():
        Node.objects.create(name="A")


def test_unique_edge_pair_enforced_by_database():
    a, b = two_nodes()
    Edge.objects.create(source=a, destination=b, latency=Decimal(1))
    with pytest.raises(IntegrityError), transaction.atomic():
        Edge.objects.create(source=a, destination=b, latency=Decimal(2))


def test_self_loop_check_constraint():
    a, _ = two_nodes()
    with pytest.raises(IntegrityError), transaction.atomic():
        Edge.objects.create(source=a, destination=a, latency=Decimal(1))


@pytest.mark.parametrize("latency", [Decimal(0), Decimal(-1)])
def test_positive_latency_check_constraint(latency):
    a, b = two_nodes()
    with pytest.raises(IntegrityError), transaction.atomic():
        Edge.objects.create(source=a, destination=b, latency=latency)


def test_history_status_consistency_check_constraint():
    with pytest.raises(IntegrityError), transaction.atomic():
        RouteHistory.objects.create(source_name="A", destination_name="B", status="FOUND")
    with pytest.raises(IntegrityError), transaction.atomic():
        RouteHistory.objects.create(
            source_name="A",
            destination_name="B",
            status="NO_PATH",
            path=["A"],
            total_latency=Decimal(1),
        )


def test_latency_is_stored_exactly():
    a, b = two_nodes()
    edge = Edge.objects.create(source=a, destination=b, latency=Decimal("0.1"))
    edge.refresh_from_db()
    assert edge.latency == Decimal("0.100")


# ------------------------------------------------------- repository translations
def test_repositories_translate_integrity_errors():
    nodes, edges = NodeRepository(), EdgeRepository()
    a, b = nodes.create("A"), nodes.create("B")
    with pytest.raises(DuplicateNodeError):
        nodes.create("A")
    edges.create(a, b, Decimal(1))
    with pytest.raises(DuplicateEdgeError):
        edges.create(a, b, Decimal(2))


def test_edge_creation_with_vanished_node_maps_to_node_not_found():
    nodes, edges = NodeRepository(), EdgeRepository()
    a, b = nodes.create("A"), nodes.create("B")
    Node.objects.filter(pk=b.pk).delete()  # simulate concurrent deletion
    # Django creates FKs as DEFERRABLE INITIALLY DEFERRED (checked at COMMIT in production);
    # inside the test's wrapping transaction we force the check to happen immediately.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    with pytest.raises(NodeNotFoundError):
        edges.create(a, b, Decimal(1))


# ------------------------------------------------------------------ transactions
def test_atomic_block_rolls_back_all_writes():
    class Boom(Exception):
        pass

    def failing_unit_of_work() -> None:
        with transaction.atomic():
            a, b = two_nodes()
            Edge.objects.create(source=a, destination=b, latency=Decimal(1))
            raise Boom

    with pytest.raises(Boom):
        failing_unit_of_work()
    assert Node.objects.count() == 0
    assert Edge.objects.count() == 0


def test_failed_insert_does_not_poison_later_work():
    nodes = NodeRepository()
    nodes.create("A")
    with pytest.raises(DuplicateNodeError):
        nodes.create("A")
    assert nodes.create("B").name == "B"  # savepoint rolled back, connection still usable


def test_node_deletion_cascades_atomically():
    service = NodeService(NodeRepository())
    a, b = two_nodes()
    Edge.objects.create(source=a, destination=b, latency=Decimal(1))
    Edge.objects.create(source=b, destination=a, latency=Decimal(1))
    service.delete_node(a.pk)
    assert Edge.objects.count() == 0
    assert list(Node.objects.values_list("name", flat=True)) == ["B"]


# --------------------------------------------------------------------- history
def test_history_is_a_snapshot_independent_of_graph_rows():
    nodes, edges, history = NodeRepository(), EdgeRepository(), HistoryRepository()
    routes = RouteService(nodes, edges, history)
    edge_service = EdgeService(nodes, edges)
    for name in ("A", "B"):
        nodes.create(name)
    edge_service.create_edge("A", "B", Decimal("2.5"))
    routes.find_shortest_route("A", "B")

    Node.objects.all().delete()
    record = RouteHistory.objects.get()
    assert (record.source_name, record.destination_name) == ("A", "B")
    assert record.path == ["A", "B"]
    assert record.total_latency == Decimal("2.5")
