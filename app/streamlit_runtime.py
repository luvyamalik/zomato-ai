"""Startup helpers for the Streamlit-hosted recommendation service.

Streamlit Community Cloud injects secrets through st.secrets. The existing
retrieve path reads process environment variables first, then .env. This
module copies Streamlit secrets into the process environment when those
variables are still empty, then initializes the catalog.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any, Mapping

from app.catalog import CatalogError, init
from app.logutil import configure_logging

LOGGER = logging.getLogger("app.streamlit_runtime")
SECRET_NAMES = (
    "GROQ_API_KEY",
    "GROQ_MODEL",
    "GROQ_TIMEOUT_SECONDS",
    "GROQ_ENV_FILE",
    "CATALOG_DATA_DIR",
    "LOG_LEVEL",
    "RECOMMEND_RATE_LIMIT",
    "RECOMMEND_GLOBAL_RATE_LIMIT",
    "RECOMMEND_RATE_WINDOW",
    "RECOMMEND_MAX_BODY_BYTES",
    "REQUEST_TIMEOUT_SECONDS",
)

_lock = threading.Lock()
_ready = False
_error: str | None = None


def apply_secrets(values: Mapping[str, Any] | None = None) -> None:
    """Copy known secrets into empty process environment variables."""
    source = values if values is not None else _streamlit_secrets()
    for name in SECRET_NAMES:
        if os.environ.get(name, "").strip():
            continue
        raw = _secret_value(source, name)
        if raw is None:
            continue
        text = str(raw).strip()
        if text:
            os.environ[name] = text


def prepare_runtime(values: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Load secrets, configure logging, and make the catalog available."""
    global _ready, _error
    with _lock:
        apply_secrets(values)
        configure_logging()
        if _ready:
            return {"status": "ready"}
        try:
            report = init()
        except CatalogError as exc:
            _ready = False
            _error = str(exc)
            LOGGER.error("catalog init failed")
            raise
        _ready = True
        _error = None
        LOGGER.info(
            "catalog ready status=%s restaurants=%s locations=%s",
            report.get("status"),
            report.get("restaurants"),
            report.get("locations"),
        )
        return report


def runtime_ready() -> bool:
    return _ready


def runtime_error() -> str | None:
    return _error


def reset_runtime_for_tests() -> None:
    global _ready, _error
    with _lock:
        _ready = False
        _error = None


def _streamlit_secrets() -> Mapping[str, Any]:
    try:
        import streamlit as st
    except ImportError:
        return {}
    try:
        return dict(st.secrets)
    except Exception:
        return {}


def _secret_value(source: Mapping[str, Any], name: str) -> Any:
    if name in source:
        return source[name]
    lowered = name.casefold()
    for key, value in source.items():
        if str(key).casefold() == lowered:
            return value
    return None
