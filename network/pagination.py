"""Offset pagination that keeps response bodies as bare JSON arrays.

Metadata is returned in headers: ``X-Total-Count`` and an RFC 8288 ``Link`` header.
"""

from __future__ import annotations

from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response


def paginated_response(
    request: Request, data: Any, *, total: int, limit: int, offset: int
) -> Response:
    response = Response(data)
    response["X-Total-Count"] = str(total)
    links = []
    if offset + limit < total:
        links.append(f'<{_page_url(request, limit, offset + limit)}>; rel="next"')
    if offset > 0:
        links.append(f'<{_page_url(request, limit, max(0, offset - limit))}>; rel="prev"')
    if links:
        response["Link"] = ", ".join(links)
    return response


# helper function to generate a page URL with the given limit and offset
def _page_url(request: Request, limit: int, offset: int) -> str:
    params = request.query_params.copy()
    params["limit"] = str(limit)
    params["offset"] = str(offset)
    return f"{request.build_absolute_uri(request.path)}?{params.urlencode()}"
