import pytest

from network.models import RouteHistory

pytestmark = pytest.mark.django_db


@pytest.fixture
def graph(make_graph):
    make_graph(["A", "B", "C", "X"], [("A", "B", 2), ("B", "C", 3)])


def route(client, source, destination):
    return client.post("/routes/shortest", {"source": source, "destination": destination})


def test_successful_query_is_recorded(client, graph):
    route(client, "A", "C")
    response = client.get("/routes/history")
    assert response.status_code == 200
    [record] = response.json()
    assert record["source"] == "A"
    assert record["destination"] == "C"
    assert record["status"] == "FOUND"
    assert record["total_latency"] == 5
    assert record["path"] == ["A", "B", "C"]
    assert record["created_at"].endswith("Z")


def test_no_path_query_is_recorded_with_nulls(client, graph):
    assert route(client, "A", "X").status_code == 404
    [record] = client.get("/routes/history").json()
    assert record["status"] == "NO_PATH"
    assert record["total_latency"] is None
    assert record["path"] is None


def test_rejected_requests_are_not_recorded(client, graph):
    route(client, "Ghost", "A")
    route(client, "", "A")
    assert client.get("/routes/history").json() == []


def test_history_is_newest_first_and_filterable(client, graph):
    route(client, "A", "B")
    route(client, "B", "C")
    route(client, "A", "C")
    assert [r["destination"] for r in client.get("/routes/history").json()] == ["C", "C", "B"]
    assert len(client.get("/routes/history", {"source": "A"}).json()) == 2
    assert len(client.get("/routes/history", {"destination": "C"}).json()) == 2
    both = client.get("/routes/history", {"source": "A", "destination": "C"}).json()
    assert len(both) == 1
    assert client.get("/routes/history", {"source": "unknown"}).json() == []


def test_history_pagination(client, graph):
    for _ in range(5):
        route(client, "A", "B")
    response = client.get("/routes/history", {"limit": 2, "offset": 4})
    assert len(response.json()) == 1
    assert response["X-Total-Count"] == "5"
    assert 'rel="prev"' in response["Link"]
    assert 'rel="next"' not in response["Link"]


def test_history_date_range(client, graph):
    route(client, "A", "B")
    RouteHistory.objects.update(created_at="2026-02-20T14:32:00Z")
    route(client, "B", "C")
    inside = client.get(
        "/routes/history", {"date_from": "2026-02-20T00:00:00Z", "date_to": "2026-02-20T23:59:59Z"}
    ).json()
    assert [r["created_at"] for r in inside] == ["2026-02-20T14:32:00Z"]
    assert len(client.get("/routes/history", {"date_from": "2026-02-21T00:00:00Z"}).json()) == 1


@pytest.mark.parametrize(
    "params",
    [
        {"date_from": "not-a-date"},
        {"date_to": "2026-13-45"},
        {"limit": 1000},
        {"date_from": "2026-03-01T00:00:00Z", "date_to": "2026-02-01T00:00:00Z"},
    ],
)
def test_invalid_history_parameters(client, graph, params):
    response = client.get("/routes/history", params)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_history_survives_node_and_edge_deletion(client, graph):
    route(client, "A", "C")
    for node in client.get("/nodes").json():
        client.delete(f"/nodes/{node['id']}")
    assert client.get("/nodes").json() == []
    [record] = client.get("/routes/history").json()
    assert record["path"] == ["A", "B", "C"]
