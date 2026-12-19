"""Domain exceptions and the centralized API error handling.

Every error leaves the API in the envelope::

    {"success": false, "error": {"code": "...", "message": "...", "details": {...}?}}
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import InterfaceError, OperationalError
from django.http import HttpRequest, HttpResponse, JsonResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """Base class for expected, client-facing business errors."""

    code = "DOMAIN_ERROR"
    http_status: int = status.HTTP_400_BAD_REQUEST
    default_message = "The request could not be processed."

    def __init__(self, message: str | None = None, *, http_status: int | None = None) -> None:
        self.message = message or self.default_message
        if http_status is not None:
            self.http_status = http_status
        super().__init__(self.message)


class DuplicateNodeError(DomainError):
    code = "DUPLICATE_NODE"
    default_message = "A node with this name already exists."


class DuplicateEdgeError(DomainError):
    code = "DUPLICATE_EDGE"
    default_message = "An edge between these nodes already exists."


class NodeNotFoundError(DomainError):
    """400 when a node is *referenced* in a request body; 404 when addressed by URL."""

    code = "NODE_NOT_FOUND"
    default_message = "Node does not exist."


class EdgeNotFoundError(DomainError):
    code = "EDGE_NOT_FOUND"
    http_status = status.HTTP_404_NOT_FOUND
    default_message = "Edge does not exist."


class SelfLoopNotAllowedError(DomainError):
    code = "SELF_LOOP_NOT_ALLOWED"
    default_message = "An edge cannot connect a node to itself."


class NoPathExistsError(DomainError):
    code = "NO_PATH_EXISTS"
    http_status = status.HTTP_404_NOT_FOUND

    def __init__(self, source: str, destination: str) -> None:
        super().__init__(f"No path exists between {source} and {destination}")


_STATUS_CODES = {
    status.HTTP_400_BAD_REQUEST: "MALFORMED_REQUEST",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_406_NOT_ACCEPTABLE: "NOT_ACCEPTABLE",
    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE: "REQUEST_TOO_LARGE",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "UNSUPPORTED_MEDIA_TYPE",
}


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"success": False, "error": error}


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """DRF ``EXCEPTION_HANDLER``: converts every exception into the error envelope."""
    if isinstance(exc, DomainError):
        return Response(error_body(exc.code, exc.message), status=exc.http_status)

    if isinstance(exc, ValidationError):
        return Response(
            error_body("VALIDATION_ERROR", "Request validation failed.", exc.detail),
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = drf_exception_handler(exc, context)  # APIException, Http404, PermissionDenied
    if response is not None:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        code = _STATUS_CODES.get(response.status_code, "ERROR")
        response.data = error_body(code, str(detail or "Request failed."))
        return response

    if isinstance(exc, OperationalError | InterfaceError):
        logger.error("Database unavailable: %s", exc)
        return Response(
            error_body("DATABASE_UNAVAILABLE", "The database is temporarily unavailable."),
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    logger.exception("Unhandled error", exc_info=exc)
    return Response(
        error_body("INTERNAL_ERROR", "An unexpected error occurred."),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def not_found_handler(request: HttpRequest, exception: Exception) -> HttpResponse:
    return JsonResponse(error_body("NOT_FOUND", "Resource not found."), status=404)


def server_error_handler(request: HttpRequest) -> HttpResponse:
    return JsonResponse(error_body("INTERNAL_ERROR", "An unexpected error occurred."), status=500)
