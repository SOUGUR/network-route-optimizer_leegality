"""Health, OpenAPI docs and error-safety (no internals leaked)."""

import pytest
from django.db import OperationalError
from rest_framework.test import APIRequestFactory

from network import views

pytestmark = pytest.mark.django_db


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_openapi_schema_and_docs_are_served(client):
    schema = client.get("/api/schema/")
    assert schema.status_code == 200
    for path in ("/nodes", "/edges", "/routes/shortest", "/routes/history"):
        assert path.encode() in schema.content
    assert client.get("/api/docs/").status_code == 200


def _call_with_failing_service(exception):
    def factory():
        raise exception

    request = APIRequestFactory().post("/nodes", {"name": "A"}, format="json")
    return views.NodeListCreateView.as_view(service_factory=factory)(request)


def test_unexpected_errors_do_not_leak_internals():
    response = _call_with_failing_service(RuntimeError("secret password=hunter2 /srv/app.py"))
    response.render()
    assert response.status_code == 500
    assert response.data["error"] == {
        "code": "INTERNAL_ERROR",
        "message": "An unexpected error occurred.",
    }
    assert b"hunter2" not in response.content
    assert b"Traceback" not in response.content


def test_database_outage_returns_503():
    response = _call_with_failing_service(OperationalError("connection refused to 10.0.0.5"))
    response.render()
    assert response.status_code == 503
    assert response.data["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert b"10.0.0.5" not in response.content
