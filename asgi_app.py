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
    prepare_runtime()
    yield


async def api_route(request: Request) -> Response:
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
        headers=response.headers,
    )


app = st.App(
    ROOT / "streamlit_app.py",
    lifespan=lifespan,
    routes=[
        Route("/health", api_route, methods=["GET"]),
        Route("/api/health", api_route, methods=["GET"]),
        Route("/api/locations", api_route, methods=["GET"]),
        Route("/api/recommend", api_route, methods=["POST"]),
    ],
)
