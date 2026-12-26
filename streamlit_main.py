"""Streamlit Community Cloud main file with the JSON API routes.

Launch from the repository root:

    streamlit run streamlit_main.py

The Streamlit page starts first. Catalog download happens after the process
is up, so Community Cloud can finish deploying before the 574 MB dataset
arrives. The Vercel frontend calls the JSON routes on this same app.
"""

from __future__ import annotations

from pathlib import Path

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route
import streamlit as st

from app.streamlit_api import client_ip, dispatch

ROOT = Path(__file__).resolve().parent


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
    routes=[
        Route("/health", api_route, methods=_METHODS),
        Route("/api/health", api_route, methods=_METHODS),
        Route("/api/locations", api_route, methods=_METHODS),
        Route("/api/recommend", api_route, methods=_METHODS),
    ],
)
