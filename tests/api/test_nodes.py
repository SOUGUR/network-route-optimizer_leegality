import pytest

pytestmark = pytest.mark.django_db


def test_create_node(client):
    response = client.post("/nodes", {"name": "ServerA"})
    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], "name": "ServerA"}


def test_duplicate_node_is_rejected(client):
    client.post("/nodes", {"name": "ServerA"})
    response = client.post("/nodes", {"name": "ServerA"})
    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "DUPLICATE_NODE"


def test_node_names_are_case_sensitive(client):
    assert client.post("/nodes", {"name": "ServerA"}).status_code == 201
    assert client.post("/nodes", {"name": "servera"}).status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": ""},
        {"name": "   "},
        {"name": None},
        {"name": "bad name!"},
        {"name": "x" * 65},
        {"name": 123},
        [],
        "text",
    ],
)
def test_invalid_node_payloads(client, payload):
    response = client.post("/nodes", payload)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_malformed_json(client):
    response = client.post("/nodes", "{not json", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["success"] is False


def test_oversized_body_rejected(client):
    response = client.post("/nodes", {"name": "a", "pad": "x" * 20_000})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"


def test_list_nodes_is_paginated(client):
    for i in range(5):
        client.post("/nodes", {"name": f"N{i}"})
    response = client.get("/nodes", {"limit": 2, "offset": 2})
    assert response.status_code == 200
    assert [n["name"] for n in response.json()] == ["N2", "N3"]
    assert response["X-Total-Count"] == "5"
    assert 'rel="next"' in response["Link"]
    assert 'rel="prev"' in response["Link"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"limit": "x"}, {"offset": -1}])
def test_pagination_bounds(client, params):
    response = client.get("/nodes", params)
    assert response.status_code == 400


def test_delete_node_cascades_to_edges(client, make_graph):
    make_graph(["A", "B", "C"], [("A", "B", 1), ("B", "C", 1), ("C", "A", 1)])
    node_id = next(n["id"] for n in client.get("/nodes").json() if n["name"] == "B")
    response = client.delete(f"/nodes/{node_id}")
    assert response.status_code == 204
    remaining = client.get("/edges").json()
    assert [(e["source"], e["destination"]) for e in remaining] == [("C", "A")]


def test_delete_unknown_node(client):
    response = client.delete("/nodes/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NODE_NOT_FOUND"


def test_unknown_url_returns_json_envelope(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_method_not_allowed_uses_envelope(client):
    response = client.put("/nodes", {"name": "A"})
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
