"""WSGI entry point for the production server."""

from __future__ import annotations

from typing import Callable, Iterable

from app.http import Application, HttpResponse, read_body_error, timeout_response

StartResponse = Callable[[str, list[tuple[str, str]]], None]


def create_app(application: Application | None = None) -> Callable:
    app = application or Application()

    def wsgi_app(environ: dict, start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET")
        path = str(environ.get("PATH_INFO") or "/")
        headers = _headers(environ)
        client_ip = str(environ.get("REMOTE_ADDR") or "unknown")
        body = b""
        body_error = None
        content_length = None
        if method == "POST":
            max_bytes = (
                app.guard.config.max_body_bytes
                if path == "/api/recommend"
                else app.guard.config.form_max_body_bytes
            )
            json_errors = path.startswith("/api/")
            content_length, body_error = read_body_error(
                environ.get("CONTENT_LENGTH"),
                max_bytes,
                json_errors=json_errors,
            )
            if body_error is None and content_length:
                try:
                    body = environ["wsgi.input"].read(content_length)
                except TimeoutError:
                    body_error = timeout_response(json_errors=json_errors)
        response = app.handle(
            method,
            path,
            headers,
            body,
            client_ip,
            content_length=content_length,
            body_error=body_error,
        )
        start_response(_status_line(response.status), _response_headers(response))
        return [response.body]

    wsgi_app.application = app  # type: ignore[attr-defined]
    return wsgi_app


application = create_app()


def _headers(environ: dict) -> dict[str, str]:
    headers: dict[str, str] = {}
    content_type = environ.get("CONTENT_TYPE")
    if content_type:
        headers["Content-Type"] = str(content_type)
    for key, value in environ.items():
        if key.startswith("HTTP_"):
            name = key[5:].replace("_", "-").title()
            headers[name] = str(value)
    return headers


def _status_line(status: int) -> str:
    reason = {
        200: "OK",
        400: "Bad Request",
        404: "Not Found",
        408: "Request Timeout",
        411: "Length Required",
        413: "Payload Too Large",
        415: "Unsupported Media Type",
        429: "Too Many Requests",
        500: "Internal Server Error",
        502: "Bad Gateway",
        503: "Service Unavailable",
    }.get(status, "OK")
    return f"{status} {reason}"


def _response_headers(response: HttpResponse) -> list[tuple[str, str]]:
    headers = [
        ("Content-Type", response.content_type),
        ("Content-Length", str(len(response.body))),
    ]
    headers.extend(response.headers.items())
    return headers
