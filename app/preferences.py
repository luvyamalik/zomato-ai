"""Validate a restaurant preference. Phase 2 only.

This module does not import the catalog, query restaurants, build a prompt,
or call a model. A valid form becomes one Preference. An invalid form becomes
field errors, and nothing else runs.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

# Phase 1 stored Zomato ratings as points out of 5 (observed values 1.8 to 4.9).
# The scale is 0 through 5, not the lowest and highest rating in the table.
RATING_SCALE_MIN = 0.0
RATING_SCALE_MAX = 5.0
MAX_COST = 100_000.0


@dataclass(frozen=True)
class FieldError:
    field: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"field": self.field, "message": self.message}


@dataclass(frozen=True)
class Preference:
    location: str
    budget: float
    cuisine: str
    min_rating: float
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "location": self.location,
            "budget": self.budget,
            "cuisine": self.cuisine,
            "min_rating": self.min_rating,
            "notes": self.notes,
        }


def parse(
    raw: Mapping[str, Any],
    *,
    locations: Sequence[str] | None = None,
) -> Preference | list[FieldError]:
    """Return a Preference, or every field error on the form.

    Location is required text. When `locations` is provided, it must be one
    of those catalog names. Cuisine, budget, and min_rating are optional.
    An empty cuisine matches any cuisine. An empty budget uses the catalog
    maximum. An empty min_rating uses 0. notes is optional and is not a
    filter. The shortlist size is fixed at 15.
    """
    if not isinstance(raw, Mapping):
        return [FieldError("form", "preferences must be a set of fields")]

    errors: list[FieldError] = []
    location = _location(raw.get("location"), errors, locations)
    budget = _budget(raw.get("budget"), errors)
    cuisine = _optional_text(raw.get("cuisine")) or ""
    min_rating = _min_rating(raw.get("min_rating"), errors)
    notes = _optional_text(raw.get("notes"))
    if errors:
        return errors
    assert location is not None
    assert budget is not None and min_rating is not None
    return Preference(
        location=location,
        budget=budget,
        cuisine=cuisine,
        min_rating=min_rating,
        notes=notes,
    )


def _required_text(value: Any, field: str, errors: list[FieldError]) -> str | None:
    text = _clean(value)
    if not text:
        errors.append(FieldError(field, f"{field} is required"))
        return None
    return text


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    return _clean(value) or None


def _location(
    value: Any,
    errors: list[FieldError],
    locations: Sequence[str] | None,
) -> str | None:
    text = _required_text(value, "location", errors)
    if text is None or locations is None:
        return text
    by_key = {name.casefold(): name for name in locations}
    match = by_key.get(text.casefold())
    if match is None:
        errors.append(FieldError("location", "location must be one of the catalog locations"))
        return None
    return match


def _budget(value: Any, errors: list[FieldError]) -> float | None:
    if value is None or (isinstance(value, str) and not _clean(value)):
        return MAX_COST
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        errors.append(FieldError("budget", "maximum cost must be a number"))
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(FieldError("budget", "maximum cost must be a number"))
        return None
    if not math.isfinite(number) or number <= 0 or number > MAX_COST:
        errors.append(
            FieldError(
                "budget",
                f"maximum cost must be greater than 0 and at most {MAX_COST:g}",
            )
        )
        return None
    return number


def _min_rating(value: Any, errors: list[FieldError]) -> float | None:
    if value is None or (isinstance(value, str) and not _clean(value)):
        return RATING_SCALE_MIN
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        errors.append(FieldError("min_rating", "minimum rating must be a number"))
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(FieldError("min_rating", "minimum rating must be a number"))
        return None
    if not math.isfinite(number) or number < RATING_SCALE_MIN or number > RATING_SCALE_MAX:
        errors.append(
            FieldError(
                "min_rating",
                f"minimum rating must be between {RATING_SCALE_MIN:g} and {RATING_SCALE_MAX:g}",
            )
        )
        return None
    return number


def _clean(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.preferences")
    parser.add_argument("--location", default="")
    parser.add_argument("--budget", default="")
    parser.add_argument("--cuisine", default="")
    parser.add_argument("--min-rating", default="", dest="min_rating")
    parser.add_argument("--notes", default="")
    args = parser.parse_args(argv)
    result = parse(
        {
            "location": args.location,
            "budget": args.budget,
            "cuisine": args.cuisine,
            "min_rating": args.min_rating,
            "notes": args.notes,
        }
    )
    if isinstance(result, Preference):
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    print(json.dumps([error.to_dict() for error in result], indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
