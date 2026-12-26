"""Development server for the recommendation form and JSON API.

Wires preferences, retrieve, and rank. One matching submission makes the
phase 3 Groq call. An invalid form never reaches it. The Next.js screen
uses the JSON routes. The HTML page stays available on /.

This ThreadingHTTPServer remains available for local testing. Production
deployments use `python -m app.serve`.

Bind address comes from --host/--port, then BACKEND_HOST/BACKEND_PORT,
then the local defaults 127.0.0.1:8765.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from app.catalog import init
from app.http import Application, HttpResponse, read_body_error, timeout_response
from app.logutil import configure_logging

LOGGER = logging.getLogger("app.main")


class AppServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        super().__init__(address, handler)
        self.application = Application()
        self.guard = self.application.guard


class AppHandler(BaseHTTPRequestHandler):
    timeout = 15

    def do_GET(self) -> None:
        self._dispatch(b"", None, None)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        application = self._application()
        max_bytes = (
            application.guard.config.max_body_bytes
            if path == "/api/recommend"
            else application.guard.config.form_max_body_bytes
        )
        json_errors = path.startswith("/api/")
        length, body_error = read_body_error(
            self.headers.get("Content-Length"),
            max_bytes,
            json_errors=json_errors,
        )
        body = b""
        if body_error is None and length:
            try:
                body = self.rfile.read(length)
            except (TimeoutError, socket.timeout):
                self.close_connection = True
                body_error = timeout_response(json_errors=json_errors)
        if body_error is not None and body_error.status in {411, 413, 408}:
            self.close_connection = True
        self._dispatch(body, length, body_error)

    def _dispatch(
        self,
        body: bytes,
        content_length: int | None,
        body_error: HttpResponse | None,
    ) -> None:
        path = urlsplit(self.path).path
        headers = {key: value for key, value in self.headers.items()}
        response = self._application().handle(
            self.command,
            path,
            headers,
            body,
            self.client_address[0],
            content_length=content_length,
            body_error=body_error,
        )
        self._write(response)

    def _application(self) -> Application:
        application = getattr(self.server, "application", None)
        if isinstance(application, Application):
            return application
        return Application()

    def _write(self, response: HttpResponse) -> None:
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        for name, value in response.headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(response.body)

    def log_message(self, format: str, *args: object) -> None:
        LOGGER.debug("%s %s", self.address_string(), format % args)


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def bind_host(explicit: str | None = None) -> str:
    if explicit is not None and explicit.strip():
        return explicit.strip()
    return os.environ.get("BACKEND_HOST", "").strip() or DEFAULT_HOST


def bind_port(explicit: int | None = None) -> int:
    if explicit is not None:
        port = explicit
    else:
        raw = os.environ.get("BACKEND_PORT", "").strip()
        if not raw:
            port = DEFAULT_PORT
        else:
            try:
                port = int(raw)
            except ValueError as exc:
                raise ValueError("BACKEND_PORT must be an integer") from exc
    if port < 1 or port > 65535:
        raise ValueError("port must be between 1 and 65535")
    return port


def serve(host: str | None = None, port: int | None = None) -> None:
    configure_logging()
    address = bind_host(host)
    bound_port = bind_port(port)
    catalog = init()
    LOGGER.info(
        "catalog ready status=%s restaurants=%s locations=%s",
        catalog.get("status"),
        catalog.get("restaurants"),
        catalog.get("locations"),
    )
    application = Application()
    AppHandler.timeout = application.guard.config.request_timeout
    server = AppServer((address, bound_port), AppHandler)
    LOGGER.info("development server listening host=%s port=%s", address, bound_port)
    stop = threading.Event()

    def request_stop(signum: int, _frame: object) -> None:
        LOGGER.info("shutdown requested signal=%s", signum)
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, request_stop)

    worker = threading.Thread(target=server.serve_forever, name="dev-http", daemon=True)
    worker.start()
    try:
        while worker.is_alive() and not stop.is_set():
            worker.join(timeout=0.5)
    except KeyboardInterrupt:
        LOGGER.info("shutdown requested signal=KeyboardInterrupt")
        stop.set()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)
        LOGGER.info("development server stopped")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.main")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args(argv)
    try:
        serve(args.host, args.port)
    except ValueError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
