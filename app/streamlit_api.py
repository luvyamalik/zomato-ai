"""JSON routes for the Streamlit host.

The Vercel frontend keeps calling the same paths. These handlers reuse the
existing Application guard, validation, and recommendation payloads.
"""

from __future__ import annotations

from typing import Mapping

from app.http import Application, HttpResponse
from app.streamlit_runtime import prepare_runtime, runtime_error

API_PATHS = {"/health", "/api/health", "/api/locations", "/api/recommend"}

_application: Application | None = None


def get_application() -> Application:
    global _application
    if _application is None:
        _application = Application()
    return _application


def reset_application_for_tests() -> None:
    global _application
    _application = None


def dispatch(
    method: str,
    path: str,
    headers: Mapping[str, str],
    body: bytes,
    client_ip: str,
) -> HttpResponse:
    """Serve one JSON route after the catalog runtime is ready."""
    try:
        prepare_runtime()
    except Exception:
        message = runtime_error() or "The catalog is unavailable."
        payload = (
            '{"status": "unavailable", "catalog": false, "message": '
            + _json_string(message)
            + "}"
        )
        return HttpResponse(
            status=503,
            body=payload.encode("utf-8"),
            content_type="application/json; charset=utf-8",
        )
    content_length = len(body) if method.upper() == "POST" else None
    return get_application().handle(
        method,
        path,
        headers,
        body,
        client_ip,
        content_length=content_length,
    )


def client_ip(remote: str | None, forwarded_for: str | None) -> str:
    if forwarded_for:
        first = forwarded_for.split(",", 1)[0].strip()
        if first:
            return first
    return (remote or "").strip() or "unknown"


def _json_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", " ")
        .replace("\r", " ")
    )
    return f'"{escaped}"'
