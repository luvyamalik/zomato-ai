"""Phase 4 and 6. Turn a Groq reply into catalog-backed recommendations.

Phase 3 already called Groq. This module does not send another request and
does not read .env. Name, cuisine, rating, and cost are copied from the
shortlist row. The model supplies order, explanations, and an optional summary.
A missing reply, prose, or a ranking with no surviving ids falls back to the
shortlist in rating order, with catalog-backed notes instead of model
explanations.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from typing import Any

from app.catalog import Restaurant
from source.phase3.retrieve import Shortlist


class RankError(Exception):
    """The Groq reply could not be turned into recommendations."""


@dataclass(frozen=True)
class Recommendation:
    id: str
    name: str
    cuisine: tuple[str, ...]
    rating: float
    cost: float
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "cuisine": list(self.cuisine),
            "rating": self.rating,
            "cost": self.cost,
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class Recommendations:
    items: tuple[Recommendation, ...]
    summary: str | None = None
    ranked_by_model: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "items": [item.to_dict() for item in self.items],
            "summary": self.summary,
            "ranked_by_model": self.ranked_by_model,
        }


UNRANKED_MESSAGE = "The model did not rank this list."


def rank(shortlist: Shortlist) -> Recommendations:
    """Return recommendations for a non-empty shortlist.

    When the model reply is missing, unreadable, or keeps no shortlist ids,
    return the catalog rows in rating order and mark the list as unranked.
    """
    if not isinstance(shortlist, Shortlist):
        raise TypeError("rank expects a Shortlist")
    if shortlist.empty or not shortlist.rows:
        raise RankError("Shortlist is empty")
    if not isinstance(shortlist.groq_reply, str) or not shortlist.groq_reply.strip():
        return _fallback(shortlist)

    try:
        payload = _parse_payload(shortlist.groq_reply)
        items = _recommendations(shortlist.rows, payload["ranking"])
        summary = _summary(payload.get("summary"))
    except RankError:
        return _fallback(shortlist)
    if not items:
        return _fallback(shortlist)
    return Recommendations(items=tuple(items), summary=summary, ranked_by_model=True)


def _fallback(shortlist: Shortlist) -> Recommendations:
    items = tuple(
        Recommendation(
            id=row.id,
            name=row.name,
            cuisine=row.cuisine,
            rating=row.rating,
            cost=row.cost,
            explanation=_catalog_explanation(row, shortlist),
        )
        for row in shortlist.rows
    )
    return Recommendations(items=items, summary=None, ranked_by_model=False)


def _catalog_explanation(row: Restaurant, shortlist: Shortlist) -> str:
    preference = shortlist.preference
    cuisine = ", ".join(row.cuisine) if row.cuisine else "its catalog cuisine"
    parts = [
        f"{row.name} is listed in {row.location}",
        f"serves {cuisine}",
        f"rated {row.rating:g}",
        f"₹{row.cost:g} for two",
    ]
    text = ", ".join(parts) + "."
    matches = [f"location {preference.location}"]
    if preference.cuisine:
        matches.append(f"cuisine {preference.cuisine}")
    matches.append(f"cost at most ₹{preference.budget:g}")
    if preference.min_rating:
        floor = shortlist.applied_min_rating
        if floor is not None and floor < preference.min_rating:
            matches.append(f"rating at least {floor:g}")
        else:
            matches.append(f"rating at least {preference.min_rating:g}")
    text += " It matches " + ", ".join(matches) + "."
    rest_type = str((row.details or {}).get("rest_type") or "").strip()
    if rest_type:
        text += f" Catalog restaurant type: {rest_type}."
    text += " The model did not rank this list, so this note uses catalog facts only."
    return text


def _parse_payload(reply: str) -> dict[str, Any]:
    try:
        payload = json.loads(reply)
    except json.JSONDecodeError as exc:
        raise RankError("Groq reply is not the required JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("ranking"), list):
        raise RankError("Groq reply is not the required JSON")
    return payload


def _summary(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _recommendations(rows: tuple[Restaurant, ...], ranking: list[Any]) -> list[Recommendation]:
    by_id = {row.id: row for row in rows}
    seen: set[str] = set()
    items: list[Recommendation] = []
    for entry in ranking:
        parsed = _ranking_item(entry)
        if parsed is None:
            continue
        item_id, explanation = parsed
        if item_id in seen or item_id not in by_id:
            continue
        seen.add(item_id)
        row = by_id[item_id]
        items.append(
            Recommendation(
                id=row.id,
                name=row.name,
                cuisine=row.cuisine,
                rating=row.rating,
                cost=row.cost,
                explanation=explanation,
            )
        )
    return items


def _ranking_item(entry: Any) -> tuple[str, str] | None:
    if not isinstance(entry, dict):
        return None
    item_id = entry.get("id")
    explanation = entry.get("explanation")
    if not isinstance(item_id, str) or not item_id.strip():
        return None
    if not isinstance(explanation, str) or not explanation.strip():
        return None
    return item_id.strip(), explanation.strip()


def main(argv: list[str] | None = None) -> int:
    from app.catalog import CatalogError
    from app.preferences import parse
    from source.phase3.retrieve import RetrieveError, prepare

    parser = argparse.ArgumentParser(prog="python -m source.phase4.rank")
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
        shortlist = prepare(parsed)
    except (RetrieveError, CatalogError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if shortlist.empty:
        print("No restaurants matched.")
        return 0
    try:
        ranked = rank(shortlist)
    except RankError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not ranked.ranked_by_model:
        print(UNRANKED_MESSAGE)
        print()
    elif ranked.summary:
        print(ranked.summary)
        print()
    for item in ranked.items:
        print(
            f"{item.name} | {', '.join(item.cuisine)} | "
            f"rating {item.rating:g} | cost {item.cost:g}"
        )
        if item.explanation:
            print(f"  {item.explanation}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
