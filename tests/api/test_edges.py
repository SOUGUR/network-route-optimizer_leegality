import pytest

pytestmark = pytest.mark.django_db


def test_create_edge(client, make_graph):
    make_graph(["ServerA", "ServerB"])
    response = client.post(
        "/edges", {"source": "ServerA", "destination": "ServerB", "latency": 12.5}
    )
    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "source": "ServerA",
        "destination": "ServerB",
        "latency": 12.5,
    }


def test_duplicate_edge_rejected_but_reverse_direction_allowed(client, make_graph):
    make_graph(["A", "B"], [("A", "B", 1)])
    duplicate = client.post("/edges", {"source": "A", "destination": "B", "latency": 2})
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "DUPLICATE_EDGE"
    reverse = client.post("/edges", {"source": "B", "destination": "A", "latency": 2})
    assert reverse.status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"destination": "B", "latency": 1},
        {"source": "A", "latency": 1},
        {"source": "A", "destination": "B"},
        {"source": "", "destination": "B", "latency": 1},
    ],
)
def test_missing_fields(client, make_graph, payload):
    make_graph(["A", "B"])
    response = client.post("/edges", payload)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "latency", [0, -5, 0.0001, "abc", None, True, "NaN", "Infinity", 1.2345, 1_000_001]
)
def test_invalid_latency(client, make_graph, latency):
    make_graph(["A", "B"])
    response = client.post("/edges", {"source": "A", "destination": "B", "latency": latency})
    assert response.status_code == 400, latency
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("source", "destination", "fragment"),
    [("Ghost", "B", "Source"), ("A", "Ghost", "Destination")],
)
def test_unknown_nodes(client, make_graph, source, destination, fragment):
    make_graph(["A", "B"])
    response = client.post("/edges", {"source": source, "destination": destination, "latency": 1})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "NODE_NOT_FOUND"
    assert fragment in error["message"]


def test_self_loop_rejected(client, make_graph):
    make_graph(["A"])
    response = client.post("/edges", {"source": "A", "destination": "A", "latency": 1})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SELF_LOOP_NOT_ALLOWED"


def test_list_and_delete_edge(client, make_graph):
    make_graph(["A", "B", "C"], [("A", "B", 1), ("B", "C", 2)])
    edges = client.get("/edges").json()
    assert len(edges) == 2
    assert client.delete(f"/edges/{edges[0]['id']}").status_code == 204
    assert len(client.get("/edges").json()) == 1
    missing = client.delete(f"/edges/{edges[0]['id']}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "EDGE_NOT_FOUND"
