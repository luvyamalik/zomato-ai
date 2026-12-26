"""Protect recommendation requests from public abuse.

Rate limits, payload size, field length, and timeouts are read from the
process environment. Local defaults stay loose enough for the demo. No
login is required.
"""

from __future__ import annotations

import math
import os
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Mapping

ALLOWED_FIELDS = ("location", "budget", "cuisine", "min_rating", "notes")
MAX_LOCATION_CHARS = 80
MAX_CUISINE_CHARS = 200
MAX_NOTES_CHARS = 500

DEFAULT_RATE_LIMIT = 30
DEFAULT_GLOBAL_RATE_LIMIT = 60
DEFAULT_RATE_WINDOW = 60
DEFAULT_MAX_BODY_BYTES = 8_192
DEFAULT_FORM_MAX_BODY_BYTES = 16_384
DEFAULT_REQUEST_TIMEOUT = 15
DEFAULT_GROQ_TIMEOUT = 30

RATE_LIMIT_MESSAGE = "Too many recommendation requests. Please wait and try again."
PAYLOAD_TOO_LARGE_MESSAGE = "The search request is too large."
UNSUPPORTED_TYPE_MESSAGE = "Send the search as JSON."
INVALID_JSON_MESSAGE = "The search request must be a JSON object."
LENGTH_REQUIRED_MESSAGE = "The search request is missing a content length."
TIMEOUT_MESSAGE = "The search request timed out. Please try again."
UNAVAILABLE_MESSAGE = "Recommendations are temporarily unavailable. Please try again."


@dataclass(frozen=True)
class GuardConfig:
    rate_limit: int
    global_rate_limit: int
    rate_window: int
    max_body_bytes: int
    form_max_body_bytes: int
    request_timeout: int
    groq_timeout: int


class RateLimiter:
    """Sliding-window counter. A new connection does not reset the count."""

    def __init__(self, limit: int, window: int) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> tuple[bool, int]:
        if self.limit <= 0:
            return True, 0
        stamp = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            cutoff = stamp - self.window
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                retry = self.window - (stamp - hits[0])
                return False, max(1, math.ceil(retry))
            hits.append(stamp)
            return True, 0


class RecommendGuard:
    def __init__(self, config: GuardConfig) -> None:
        self.config = config
        self.client_limiter = RateLimiter(config.rate_limit, config.rate_window)
        self.global_limiter = RateLimiter(config.global_rate_limit, config.rate_window)

    @classmethod
    def from_env(cls) -> RecommendGuard:
        return cls(load_config())

    def check_rate(self, client_ip: str) -> tuple[bool, int]:
        allowed, retry = self.client_limiter.allow(client_ip or "unknown")
        if not allowed:
            return False, retry
        return self.global_limiter.allow("*")


def load_config() -> GuardConfig:
    return GuardConfig(
        rate_limit=_env_int("RECOMMEND_RATE_LIMIT", DEFAULT_RATE_LIMIT, minimum=0),
        global_rate_limit=_env_int("RECOMMEND_GLOBAL_RATE_LIMIT", DEFAULT_GLOBAL_RATE_LIMIT, minimum=0),
        rate_window=_env_int("RECOMMEND_RATE_WINDOW", DEFAULT_RATE_WINDOW, minimum=1),
        max_body_bytes=_env_int("RECOMMEND_MAX_BODY_BYTES", DEFAULT_MAX_BODY_BYTES, minimum=1),
        form_max_body_bytes=_env_int("FORM_MAX_BODY_BYTES", DEFAULT_FORM_MAX_BODY_BYTES, minimum=1),
        request_timeout=_env_int("REQUEST_TIMEOUT_SECONDS", DEFAULT_REQUEST_TIMEOUT, minimum=1),
        groq_timeout=_env_int("GROQ_TIMEOUT_SECONDS", DEFAULT_GROQ_TIMEOUT, minimum=1),
    )


def json_content_type(value: str | None) -> bool:
    if not value:
        return False
    media = value.split(";", 1)[0].strip().casefold()
    return media == "application/json"


def validate_recommend_body(raw: Mapping[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    extra = sorted(str(key) for key in raw.keys() if key not in ALLOWED_FIELDS)
    if extra:
        errors["form"] = "The search request contains unknown fields."
        return errors
    location = raw.get("location")
    if location is not None and not isinstance(location, str):
        errors["location"] = "location must be text"
    elif isinstance(location, str) and len(location) > MAX_LOCATION_CHARS:
        errors["location"] = f"location must be at most {MAX_LOCATION_CHARS} characters"
    cuisine = raw.get("cuisine")
    if cuisine is not None and not isinstance(cuisine, (str, int, float)):
        errors["cuisine"] = "cuisine must be text"
    elif cuisine is not None and len(str(cuisine)) > MAX_CUISINE_CHARS:
        errors["cuisine"] = f"cuisine must be at most {MAX_CUISINE_CHARS} characters"
    notes = raw.get("notes")
    if notes is not None and not isinstance(notes, str):
        errors["notes"] = "notes must be text"
    elif isinstance(notes, str) and len(notes) > MAX_NOTES_CHARS:
        errors["notes"] = f"notes must be at most {MAX_NOTES_CHARS} characters"
    return errors


def parse_content_length(value: str | None) -> int | None:
    if value is None or value.strip() == "":
        return None
    try:
        length = int(value)
    except ValueError:
        return None
    if length < 0:
        return None
    return length


def _env_int(name: str, default: int, *, minimum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value
