"""Streamlit Community Cloud entrypoint with the JSON API routes.

Launch from the repository root:

    streamlit run asgi_app.py
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route
import streamlit as st

from app.streamlit_api import client_ip, dispatch
from app.streamlit_runtime import prepare_runtime

ROOT = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app: st.App):
    # A failed first catalog build must leave the process up so Community
    # Cloud can show the error instead of stopping the container.
    try:
        prepare_runtime()
    except Exception:
        pass
    yield


def _public_headers(headers: dict[str, str]) -> dict[str, str]:
    public = dict(headers)
    public.setdefault("Access-Control-Allow-Origin", "*")
    public.setdefault("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    public.setdefault("Access-Control-Allow-Headers", "Content-Type")
    return public


async def api_route(request: Request) -> Response:
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=_public_headers({}))
    body = await request.body()
    headers = {key: value for key, value in request.headers.items()}
    remote = request.client.host if request.client else None
    response = dispatch(
        request.method,
        request.url.path,
        headers,
        body,
        client_ip(remote, request.headers.get("x-forwarded-for")),
    )
    return Response(
        content=response.body,
        status_code=response.status,
        media_type=response.content_type,
        headers=_public_headers(response.headers),
    )


_METHODS = ["GET", "POST", "OPTIONS"]

app = st.App(
    ROOT / "streamlit_app.py",
    lifespan=lifespan,
    routes=[
        Route("/health", api_route, methods=_METHODS),
        Route("/api/health", api_route, methods=_METHODS),
        Route("/api/locations", api_route, methods=_METHODS),
        Route("/api/recommend", api_route, methods=_METHODS),
    ],
)
