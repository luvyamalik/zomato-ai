"""Production Waitress server for the recommendation API.

Local development stays on `python -m app.main`. This process is the
deployment server: Waitress, health checks, request logging, and graceful
shutdown.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import threading
from typing import Any

from waitress.server import create_server

from app.catalog import init
from app.guard import load_config
from app.logutil import configure_logging
from app.main import DEFAULT_HOST, DEFAULT_PORT, bind_host, bind_port
from app.wsgi import create_app

LOGGER = logging.getLogger("app.serve")
DEFAULT_THREADS = 8


def server_threads() -> int:
    raw = os.environ.get("SERVER_THREADS", "").strip()
    if not raw:
        return DEFAULT_THREADS
    try:
        threads = int(raw)
    except ValueError as exc:
        raise ValueError("SERVER_THREADS must be an integer") from exc
    if threads < 1:
        raise ValueError("SERVER_THREADS must be at least 1")
    return threads


def channel_timeout() -> int:
    raw = os.environ.get("SERVER_CHANNEL_TIMEOUT", "").strip()
    if raw:
        try:
            timeout = int(raw)
        except ValueError as exc:
            raise ValueError("SERVER_CHANNEL_TIMEOUT must be an integer") from exc
        if timeout < 1:
            raise ValueError("SERVER_CHANNEL_TIMEOUT must be at least 1")
        return timeout
    config = load_config()
    return max(config.request_timeout, config.groq_timeout) + 10


def serve(host: str | None = None, port: int | None = None) -> None:
    configure_logging()
    address = bind_host(host)
    bound_port = bind_port(port)
    threads = server_threads()
    timeout = channel_timeout()
    catalog = init()
    LOGGER.info(
        "catalog ready status=%s restaurants=%s locations=%s",
        catalog.get("status"),
        catalog.get("restaurants"),
        catalog.get("locations"),
    )
    application = create_app()
    server = create_server(
        application,
        host=address,
        port=bound_port,
        threads=threads,
        channel_timeout=timeout,
        ident="restaurant-catalog",
    )
    stop = threading.Event()

    def request_stop(signum: int, _frame: Any) -> None:
        LOGGER.info("shutdown requested signal=%s", signum)
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, request_stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, request_stop)

    LOGGER.info(
        "listening host=%s port=%s threads=%s channel_timeout=%s",
        address,
        bound_port,
        threads,
        timeout,
    )
    worker = threading.Thread(target=server.run, name="waitress", daemon=True)
    worker.start()
    try:
        while worker.is_alive() and not stop.is_set():
            worker.join(timeout=0.5)
    except KeyboardInterrupt:
        LOGGER.info("shutdown requested signal=KeyboardInterrupt")
        stop.set()
    finally:
        LOGGER.info("stopping server")
        server.close()
        worker.join(timeout=timeout)
        LOGGER.info("server stopped")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.serve")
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
