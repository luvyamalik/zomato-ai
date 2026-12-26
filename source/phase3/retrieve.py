"""Phase 3. Filter the catalog, build the prompt, and call Groq.

An empty filter stops before any prompt or request. GROQ_API_KEY and
GROQ_MODEL are read from the process environment first, then from the
project .env file. They are never hardcoded.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.catalog import CatalogError, Restaurant, find
from app.preferences import Preference, parse

SHORTLIST_LIMIT = 15
LOW_RESULT_COUNT = 5
RATING_RELAX_STEP = 0.5

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV = ROOT / ".env"
PROMPT_PATH = Path(__file__).with_name("prompt.txt")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
TEMPERATURE = 0.2

Complete = Callable[[str, str], str]
LOGGER = logging.getLogger("source.phase3.retrieve")


class RetrieveError(Exception):
    """The shortlist could not be sent to Groq."""


@dataclass(frozen=True)
class Shortlist:
    preference: Preference
    rows: tuple[Restaurant, ...]
    empty: bool
    prompt: str | None = None
    groq_reply: str | None = None
    groq_error: str | None = None
    applied_min_rating: float | None = None
    rating_relaxed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "preference": self.preference.to_dict(),
            "rows": [row.to_dict() for row in self.rows],
            "empty": self.empty,
            "prompt": self.prompt,
            "groq_reply": self.groq_reply,
            "groq_error": self.groq_error,
            "applied_min_rating": self.applied_min_rating,
            "rating_relaxed": self.rating_relaxed,
        }


def prepare(
    preference: Preference,
    *,
    data_dir: Path | None = None,
    env_path: Path | None = None,
    limit: int | None = None,
    complete: Complete | None = None,
) -> Shortlist:
    """Return a shortlist. Call Groq only when the filter returns rows."""
    if not isinstance(preference, Preference):
        raise TypeError("prepare expects a Preference")
    cap = SHORTLIST_LIMIT if limit is None else limit
    if not isinstance(cap, int) or isinstance(cap, bool) or cap < 1:
        raise ValueError("limit must be a positive integer")

    applied_min_rating = preference.min_rating
    rating_relaxed = False
    rows = _filter(preference, applied_min_rating, SHORTLIST_LIMIT, data_dir)
    floor = preference.min_rating
    while len(rows) < LOW_RESULT_COUNT:
        lowered = max(0.0, floor - RATING_RELAX_STEP)
        if floor - lowered < 1e-9:
            break
        wider = _filter(preference, lowered, SHORTLIST_LIMIT, data_dir)
        floor = lowered
        if len(wider) > len(rows):
            rows = wider
            applied_min_rating = lowered
            rating_relaxed = True
        elif not rows:
            applied_min_rating = lowered
    if cap < len(rows):
        rows = rows[:cap]
    LOGGER.debug("shortlist ready rows=%s", len(rows))
    if not rows:
        LOGGER.debug("empty match, skip groq")
        return Shortlist(
            preference=preference,
            rows=(),
            empty=True,
            applied_min_rating=applied_min_rating,
            rating_relaxed=False,
        )

    prompt = build_prompt(
        preference,
        rows,
        applied_min_rating=applied_min_rating,
        rating_relaxed=rating_relaxed,
    )
    env_file = env_path if env_path is not None else default_env_path()
    reply: str | None = None
    groq_error: str | None = None
    try:
        api_key = read_api_key(env_file)
        LOGGER.debug("ranking shortlist rows=%s stub=%s", len(rows), complete is not None)
        reply = complete(prompt, api_key) if complete is not None else _call_groq(prompt, api_key, env_file)
        LOGGER.debug("ranking finished reply_chars=%s", len(reply) if isinstance(reply, str) else 0)
    except RetrieveError as exc:
        groq_error = str(exc)
        reply = None
        LOGGER.warning("groq ranking unavailable reason=%s", groq_error)
    return Shortlist(
        preference=preference,
        rows=tuple(rows),
        empty=False,
        prompt=prompt,
        groq_reply=reply,
        groq_error=groq_error,
        applied_min_rating=applied_min_rating,
        rating_relaxed=rating_relaxed,
    )


def _filter(
    preference: Preference,
    min_rating: float,
    limit: int,
    data_dir: Path | None,
) -> list[Restaurant]:
    return find(
        preference.location,
        preference.cuisine,
        None,
        min_rating,
        limit,
        max_cost=preference.budget,
        data_dir=data_dir,
    )


def build_prompt(
    preference: Preference,
    rows: list[Restaurant],
    *,
    applied_min_rating: float | None = None,
    rating_relaxed: bool = False,
) -> str:
    """Fill source/phase3/prompt.txt. Only these rows may be named."""
    sections = _prompt_sections()
    rating = preference.min_rating if applied_min_rating is None else applied_min_rating
    rating_values = {"rating": f"{rating:g}", "requested_rating": f"{preference.min_rating:g}"}
    rating_key = "lowered" if rating_relaxed else "kept"
    rating_line = sections[rating_key].format(**rating_values)
    return sections["user"].format(
        count=len(rows),
        rating_line=rating_line,
        location=preference.location,
        budget=f"{preference.budget:g}",
        cuisine=preference.cuisine or "any",
        rating=f"{rating:g}",
        notes=preference.notes or "none",
        restaurants=json.dumps([_restaurant_fact(row) for row in rows], indent=2),
    )


def _prompt_sections() -> dict[str, str]:
    """Read the system text, the user template, and the two rating sentences."""
    text = PROMPT_PATH.read_text(encoding="utf-8")
    sections: dict[str, list[str]] = {}
    name: str | None = None
    for line in text.splitlines():
        if line.startswith("===== ") and line.endswith(" ====="):
            name = line.strip("= ").strip()
            sections[name] = []
            continue
        if name is None:
            continue
        sections[name].append(line)
    user = "\n".join(sections.get("user", [])).strip()
    system = "\n".join(sections.get("system", [])).strip()
    rating_lines = _rating_lines("\n".join(sections.get("rating lines", [])))
    if not user or not system or "kept" not in rating_lines or "lowered" not in rating_lines:
        raise RetrieveError(f"Prompt file is incomplete: {PROMPT_PATH.name}")
    return {"user": user, "system": system, **rating_lines}


def _rating_lines(section: str) -> dict[str, str]:
    lines: dict[str, list[str]] = {}
    name: str | None = None
    for line in section.splitlines():
        if line.startswith("kept:") or line.startswith("lowered:"):
            name, _, rest = line.partition(":")
            lines[name] = [rest.strip()]
            continue
        if name is not None and line.strip():
            lines[name].append(line.strip())
    return {key: " ".join(parts).strip() for key, parts in lines.items()}


def system_prompt() -> str:
    return _prompt_sections()["system"]


def default_env_path() -> Path:
    configured = os.environ.get("GROQ_ENV_FILE", "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_ENV


def read_api_key(env_path: Path) -> str:
    key = _config_value("GROQ_API_KEY", env_path)
    if not key:
        raise RetrieveError("GROQ_API_KEY is missing")
    return key


def read_model(env_path: Path) -> str:
    return _config_value("GROQ_MODEL", env_path) or DEFAULT_MODEL


def read_timeout(env_path: Path | None = None) -> int:
    env_path = default_env_path() if env_path is None else env_path
    raw = _config_value("GROQ_TIMEOUT_SECONDS", env_path)
    if not raw:
        return 30
    try:
        timeout = int(raw)
    except ValueError as exc:
        raise RetrieveError("GROQ_TIMEOUT_SECONDS must be an integer") from exc
    if timeout < 1:
        raise RetrieveError("GROQ_TIMEOUT_SECONDS must be at least 1")
    return timeout


def _config_value(name: str, env_path: Path) -> str:
    process = os.environ.get(name, "").strip()
    if process:
        return process
    return _read_env(env_path).get(name, "").strip()


def _read_env(env_path: Path) -> dict[str, str]:
    if not env_path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, raw_value = stripped.split("=", 1)
        values[name.strip()] = raw_value.strip().strip('"').strip("'")
    return values


def _restaurant_fact(row: Restaurant) -> dict[str, Any]:
    fact: dict[str, Any] = {
        "id": row.id,
        "name": row.name,
        "location": row.location,
        "cuisine": list(row.cuisine),
        "cost": row.cost,
        "rating": row.rating,
    }
    details = {
        key: value
        for key, value in row.details.items()
        if value not in ("", None, [], {})
    }
    if details:
        fact["details"] = details
    return fact


def _call_groq(prompt: str, api_key: str, env_path: Path | None = None) -> str:
    env_path = default_env_path() if env_path is None else env_path
    timeout = read_timeout(env_path)
    model = read_model(env_path)
    LOGGER.info("groq request start timeout=%s", timeout)
    body = json.dumps(
        {
            "model": model,
            "temperature": TEMPERATURE,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt(),
                },
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        GROQ_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "restaurant-catalog/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except TimeoutError as exc:
        raise RetrieveError("Groq request timed out") from exc
    except urllib.error.HTTPError as exc:
        raise RetrieveError(f"Groq request failed with status {exc.code}") from exc
    except urllib.error.URLError as exc:
        LOGGER.warning("groq network error type=%s", type(exc).__name__)
        if isinstance(exc.reason, TimeoutError):
            raise RetrieveError("Groq request timed out") from exc
        raise RetrieveError("Groq request failed") from exc
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RetrieveError("Groq reply did not include a message") from exc
    if not isinstance(content, str) or not content.strip():
        raise RetrieveError("Groq reply did not include a message")
    return content


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m source.phase3.retrieve")
    parser.add_argument("--location", required=True)
    parser.add_argument("--budget", required=True)
    parser.add_argument("--cuisine", required=True)
    parser.add_argument("--min-rating", required=True, type=float)
    parser.add_argument("--notes", default="")
    args = parser.parse_args(argv)
    parsed = parse(
        {
            "location": args.location,
            "budget": args.budget,
            "cuisine": args.cuisine,
            "min_rating": args.min_rating,
            "notes": args.notes,
        }
    )
    if isinstance(parsed, list):
        print(json.dumps([error.to_dict() for error in parsed], indent=2), file=sys.stderr)
        return 1
    try:
        result = prepare(parsed)
    except (RetrieveError, CatalogError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if result.empty:
        print("No restaurants matched.")
        return 0
    if result.groq_error:
        print(result.groq_error, file=sys.stderr)
        return 1
    print(result.groq_reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
