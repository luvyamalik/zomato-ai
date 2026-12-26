"""Shared HTTP request handling for the development and production servers.

The Next.js screen keeps the same JSON routes. Health checks confirm the
process is up and the catalog can be read. Recommendation ranking stays in
the existing retrieve and rank modules.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.parse import parse_qs

from app.api import health_payload, locations_payload, read_json, recommend_payload
from app.catalog import CatalogError, locations
from app.guard import (
    INVALID_JSON_MESSAGE,
    LENGTH_REQUIRED_MESSAGE,
    PAYLOAD_TOO_LARGE_MESSAGE,
    RATE_LIMIT_MESSAGE,
    UNAVAILABLE_MESSAGE,
    UNSUPPORTED_TYPE_MESSAGE,
    RecommendGuard,
    json_content_type,
    parse_content_length,
    validate_recommend_body,
)
from app.ui import blank_page, build_page, render_page

LOGGER = logging.getLogger("app.http")
HEALTH_PATHS = {"/health", "/api/health"}


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes
    content_type: str
    headers: dict[str, str] = field(default_factory=dict)


class Application:
    def __init__(self, guard: RecommendGuard | None = None) -> None:
        self.guard = guard or RecommendGuard.from_env()

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        client_ip: str,
        *,
        content_length: int | None = None,
        body_error: HttpResponse | None = None,
    ) -> HttpResponse:
        started = time.perf_counter()
        try:
            response = self._route(
                method.upper(),
                path,
                headers,
                body,
                client_ip,
                content_length=content_length,
                body_error=body_error,
            )
        except Exception:
            LOGGER.exception("request failed method=%s path=%s", method, path)
            response = _json(500, {"status": "failed", "message": UNAVAILABLE_MESSAGE, "items": []})
        duration_ms = (time.perf_counter() - started) * 1000
        LOGGER.info(
            "%s %s %s %.1fms",
            method.upper(),
            path,
            response.status,
            duration_ms,
        )
        return response

    def _route(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        client_ip: str,
        *,
        content_length: int | None,
        body_error: HttpResponse | None,
    ) -> HttpResponse:
        if method == "GET" and path in HEALTH_PATHS:
            status, payload = health_payload()
            return _json(status, payload)
        if method == "GET" and path == "/api/locations":
            return _json(200, locations_payload(_catalog_locations()))
        if method == "GET" and path == "/":
            return _html(200, render_page(blank_page(_catalog_locations())))
        if method == "POST" and path == "/api/recommend":
            return self._recommend(headers, body, client_ip, content_length, body_error)
        if method == "POST" and path == "/":
            return self._form(body, client_ip, content_length, body_error)
        if path.startswith("/api/"):
            return _json(404, {"status": "failed", "message": "Not found", "items": []})
        return _html(404, "Not found")

    def _recommend(
        self,
        headers: Mapping[str, str],
        body: bytes,
        client_ip: str,
        content_length: int | None,
        body_error: HttpResponse | None,
    ) -> HttpResponse:
        if body_error is not None:
            return body_error
        size_error = _body_size_error(content_length, self.guard.config.max_body_bytes, json_errors=True)
        if size_error is not None:
            return size_error
        limited = self._rate_limited(client_ip, json_errors=True)
        if limited is not None:
            return limited
        if not json_content_type(_header(headers, "Content-Type")):
            return _json(415, {"status": "failed", "message": UNSUPPORTED_TYPE_MESSAGE, "items": []})
        try:
            raw = read_json(body)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return _json(400, {"status": "errors", "errors": {"form": INVALID_JSON_MESSAGE}, "items": []})
        field_errors = validate_recommend_body(raw)
        if field_errors:
            return _json(400, {"status": "errors", "errors": field_errors, "items": []})
        status, payload = recommend_payload(raw, catalog_locations=_catalog_locations())
        if status == 502:
            payload = {**payload, "message": UNAVAILABLE_MESSAGE}
        return _json(status, payload)

    def _form(
        self,
        body: bytes,
        client_ip: str,
        content_length: int | None,
        body_error: HttpResponse | None,
    ) -> HttpResponse:
        if body_error is not None:
            return body_error
        size_error = _body_size_error(content_length, self.guard.config.form_max_body_bytes, json_errors=False)
        if size_error is not None:
            return size_error
        limited = self._rate_limited(client_ip, json_errors=False)
        if limited is not None:
            return limited
        raw = {
            key: values[0]
            for key, values in parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True).items()
            if values
        }
        return _html(200, render_page(build_page(raw, locations=_catalog_locations())))

    def _rate_limited(self, client_ip: str, *, json_errors: bool) -> HttpResponse | None:
        allowed, retry_after = self.guard.check_rate(client_ip)
        if allowed:
            return None
        headers = {"Retry-After": str(retry_after)}
        if json_errors:
            return _json(429, {"status": "failed", "message": RATE_LIMIT_MESSAGE, "items": []}, headers)
        return _html(429, RATE_LIMIT_MESSAGE, headers)


def read_body_error(content_length_header: str | None, max_bytes: int, *, json_errors: bool) -> tuple[int | None, HttpResponse | None]:
    length = parse_content_length(content_length_header)
    if length is None:
        return None, _reject(411, LENGTH_REQUIRED_MESSAGE, json_errors=json_errors)
    if length > max_bytes:
        return length, _reject(413, PAYLOAD_TOO_LARGE_MESSAGE, json_errors=json_errors)
    return length, None


def timeout_response(*, json_errors: bool) -> HttpResponse:
    from app.guard import TIMEOUT_MESSAGE

    return _reject(408, TIMEOUT_MESSAGE, json_errors=json_errors)


def _catalog_locations() -> tuple[str, ...]:
    try:
        return tuple(locations())
    except CatalogError:
        return ()


def _body_size_error(content_length: int | None, max_bytes: int, *, json_errors: bool) -> HttpResponse | None:
    if content_length is None:
        return _reject(411, LENGTH_REQUIRED_MESSAGE, json_errors=json_errors)
    if content_length > max_bytes:
        return _reject(413, PAYLOAD_TOO_LARGE_MESSAGE, json_errors=json_errors)
    return None


def _reject(status: int, message: str, *, json_errors: bool) -> HttpResponse:
    if json_errors:
        return _json(status, {"status": "failed", "message": message, "items": []})
    return _html(status, message)


def _json(status: int, payload: dict[str, Any], headers: dict[str, str] | None = None) -> HttpResponse:
    return HttpResponse(
        status=status,
        body=json.dumps(payload).encode("utf-8"),
        content_type="application/json; charset=utf-8",
        headers=headers or {},
    )


def _html(status: int, content: str, headers: dict[str, str] | None = None) -> HttpResponse:
    return HttpResponse(
        status=status,
        body=content.encode("utf-8"),
        content_type="text/html; charset=utf-8",
        headers=headers or {},
    )


def _header(headers: Mapping[str, str], name: str) -> str | None:
    if name in headers:
        return headers[name]
    wanted = name.casefold()
    for key, value in headers.items():
        if key.casefold() == wanted:
            return value
    return None
