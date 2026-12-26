"""JSON endpoints for the Next.js screen.

The HTML page in ui.py stays the phase 5 path. These handlers call the same
preference, retrieve, and rank functions and return catalog fields only.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping

from app.catalog import CatalogError, Restaurant, catalog_status, locations
from app.preferences import FieldError, Preference, parse
from source.phase3.retrieve import RetrieveError, Shortlist, prepare
from source.phase4.rank import UNRANKED_MESSAGE, RankError, Recommendations, rank

Prepare = Callable[[Preference], Shortlist]
Rank = Callable[[Shortlist], Recommendations]


def locations_payload(catalog_locations: tuple[str, ...] | None = None) -> dict[str, Any]:
    names = catalog_locations if catalog_locations is not None else _safe_locations()
    return {"locations": list(names)}


def health_payload() -> tuple[int, dict[str, Any]]:
    """Report process availability and whether the catalog can be read."""
    try:
        status = catalog_status()
    except CatalogError:
        return 503, {"status": "unavailable", "catalog": False}
    return 200, {
        "status": "ok",
        "catalog": True,
        "restaurants": status["restaurants"],
        "locations": status["locations"],
    }


def recommend_payload(
    raw: Mapping[str, Any],
    *,
    catalog_locations: tuple[str, ...] | None = None,
    prepare_fn: Prepare = prepare,
    rank_fn: Rank = rank,
) -> tuple[int, dict[str, Any]]:
    """Validate, filter, and rank. Field errors never call retrieve."""
    names = catalog_locations if catalog_locations is not None else _safe_locations()
    parsed = parse(raw, locations=names)
    if isinstance(parsed, list):
        return 400, {
            "status": "errors",
            "errors": _error_map(parsed),
            "items": [],
        }
    try:
        shortlist = prepare_fn(parsed)
    except (RetrieveError, CatalogError, ValueError) as exc:
        return 502, {
            "status": "failed",
            "message": str(exc),
            "preference": parsed.to_dict(),
            "items": [],
        }
    if shortlist.empty:
        return 200, {
            "status": "empty",
            "preference": parsed.to_dict(),
            "applied_min_rating": shortlist.applied_min_rating,
            "rating_relaxed": False,
            "items": [],
        }
    try:
        ranked = rank_fn(shortlist)
    except RankError as exc:
        return 502, {
            "status": "failed",
            "message": str(exc),
            "preference": parsed.to_dict(),
            "applied_min_rating": shortlist.applied_min_rating,
            "rating_relaxed": shortlist.rating_relaxed,
            "items": [],
        }
    rows = {row.id: row for row in shortlist.rows}
    unranked = not ranked.ranked_by_model
    return 200, {
        "status": "unranked" if unranked else "ranked",
        "preference": parsed.to_dict(),
        "summary": None if unranked else ranked.summary,
        "message": UNRANKED_MESSAGE if unranked else None,
        "ranked_by_model": ranked.ranked_by_model,
        "applied_min_rating": shortlist.applied_min_rating,
        "rating_relaxed": shortlist.rating_relaxed,
        "items": [_card(item.to_dict(), rows.get(item.id)) for item in ranked.items],
    }


def read_json(body: bytes) -> dict[str, Any]:
    if not body:
        return {}
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    return payload


def _card(item: dict[str, Any], row: Restaurant | None) -> dict[str, Any]:
    card = dict(item)
    if row is None:
        card["location"] = ""
        card["address"] = ""
        card["rest_type"] = ""
        return card
    details = row.details or {}
    card["location"] = row.location
    card["address"] = str(details.get("address") or "")
    card["rest_type"] = str(details.get("rest_type") or "")
    return card


def _error_map(errors: list[FieldError]) -> dict[str, str]:
    return {error.field: error.message for error in errors}


def _safe_locations() -> tuple[str, ...]:
    try:
        return tuple(locations())
    except CatalogError:
        return ()
