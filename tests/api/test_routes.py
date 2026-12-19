import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def pdf_graph(make_graph):
    make_graph(
        ["ServerA", "ServerB", "ServerC", "ServerD", "Island"],
        [
            ("ServerA", "ServerB", 12.5),
            ("ServerB", "ServerD", 10.9),
            ("ServerA", "ServerD", 30),
            ("ServerA", "ServerC", 5),
            ("ServerC", "ServerD", 40),
        ],
    )


def test_shortest_route_matches_assessment_example(client, pdf_graph):
    response = client.post("/routes/shortest", {"source": "ServerA", "destination": "ServerD"})
    assert response.status_code == 200
    assert response.json() == {"total_latency": 23.4, "path": ["ServerA", "ServerB", "ServerD"]}


def test_source_equals_destination(client, pdf_graph):
    response = client.post("/routes/shortest", {"source": "ServerA", "destination": "ServerA"})
    assert response.status_code == 200
    assert response.json() == {"total_latency": 0, "path": ["ServerA"]}


def test_no_path_returns_404_with_documented_message(client, pdf_graph):
    response = client.post("/routes/shortest", {"source": "ServerA", "destination": "Island"})
    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {
            "code": "NO_PATH_EXISTS",
            "message": "No path exists between ServerA and Island",
        },
    }


def test_edges_are_directed_in_routing(client, pdf_graph):
    response = client.post("/routes/shortest", {"source": "ServerD", "destination": "ServerA"})
    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"source": "ServerA"},
        {"destination": "ServerA"},
        {"source": "", "destination": "A"},
        {"source": "A" * 65, "destination": "A"},
    ],
)
def test_invalid_route_request(client, pdf_graph, payload):
    response = client.post("/routes/shortest", payload)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("source", "destination"), [("Ghost", "ServerA"), ("ServerA", "Ghost"), ("Ghost", "Ghost")]
)
def test_nonexistent_nodes_return_400(client, pdf_graph, source, destination):
    response = client.post("/routes/shortest", {"source": source, "destination": destination})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "NODE_NOT_FOUND"


def test_equal_cost_routes_are_deterministic(client, make_graph):
    make_graph(["S", "A", "B", "T"], [("S", "B", 1), ("S", "A", 1), ("B", "T", 1), ("A", "T", 1)])
    for _ in range(3):
        body = client.post("/routes/shortest", {"source": "S", "destination": "T"}).json()
        assert body == {"total_latency": 2, "path": ["S", "A", "T"]}


def test_route_reflects_graph_changes(client, pdf_graph):
    request = {"source": "ServerA", "destination": "ServerD"}
    edge_id = next(
        e["id"]
        for e in client.get("/edges").json()
        if (e["source"], e["destination"]) == ("ServerB", "ServerD")
    )
    client.delete(f"/edges/{edge_id}")
    assert client.post("/routes/shortest", request).json() == {
        "total_latency": 30,
        "path": ["ServerA", "ServerD"],
    }
