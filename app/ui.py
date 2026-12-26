"""Render the preference form and the recommendation list.

The page calls preferences, then retrieve, then rank. It does not build the
prompt and it does not parse model JSON itself. Catalog facts and the model's
explanation are rendered as separate blocks.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from app.catalog import CatalogError
from app.preferences import MAX_COST, FieldError, Preference, parse
from source.phase3.retrieve import LOW_RESULT_COUNT, RetrieveError, Shortlist, prepare
from source.phase4.rank import UNRANKED_MESSAGE, RankError, Recommendation, Recommendations, rank

FIELDS = ("location", "budget", "cuisine", "min_rating", "notes")
Prepare = Callable[[Preference], Shortlist]
Rank = Callable[[Shortlist], Recommendations]


@dataclass(frozen=True)
class Page:
    values: dict[str, str]
    errors: dict[str, str]
    status: str
    message: str | None = None
    preference: Preference | None = None
    summary: str | None = None
    items: tuple[Recommendation, ...] = ()
    locations: tuple[str, ...] = ()
    applied_min_rating: float | None = None
    rating_relaxed: bool = False
    ranked_by_model: bool = True


def blank_page(locations: Sequence[str] = ()) -> Page:
    """The first screen, before the user submits anything."""
    values = {field: "" for field in FIELDS}
    return Page(values=values, errors={}, status="form", locations=tuple(locations))


def build_page(
    raw: Mapping[str, Any],
    *,
    locations: Sequence[str] | None = None,
    prepare_fn: Prepare = prepare,
    rank_fn: Rank = rank,
) -> Page:
    """Validate the form, then filter and rank. Field errors stop the request."""
    values = {field: _text(raw.get(field)) for field in FIELDS}
    catalog_locations = tuple(locations or ())
    parsed = parse(raw, locations=locations)
    if isinstance(parsed, list):
        return Page(
            values=values,
            errors=_error_map(parsed),
            status="errors",
            locations=catalog_locations,
        )
    try:
        shortlist = prepare_fn(parsed)
    except (RetrieveError, CatalogError, ValueError) as exc:
        return Page(
            values=values,
            errors={},
            status="failed",
            message=str(exc),
            preference=parsed,
            locations=catalog_locations,
        )
    if shortlist.empty:
        return Page(
            values=values,
            errors={},
            status="empty",
            preference=parsed,
            locations=catalog_locations,
            applied_min_rating=shortlist.applied_min_rating,
        )
    try:
        ranked = rank_fn(shortlist)
    except RankError as exc:
        return Page(
            values=values,
            errors={},
            status="failed",
            message=str(exc),
            preference=parsed,
            locations=catalog_locations,
            applied_min_rating=shortlist.applied_min_rating,
            rating_relaxed=shortlist.rating_relaxed,
        )
    unranked = not ranked.ranked_by_model
    return Page(
        values=values,
        errors={},
        status="unranked" if unranked else "ranked",
        message=UNRANKED_MESSAGE if unranked else None,
        preference=parsed,
        summary=None if unranked else ranked.summary,
        items=ranked.items,
        locations=catalog_locations,
        applied_min_rating=shortlist.applied_min_rating,
        rating_relaxed=shortlist.rating_relaxed,
        ranked_by_model=ranked.ranked_by_model,
    )


def render_page(page: Page) -> str:
    """Return one HTML document. Submitted values stay in the form."""
    return "\n".join(
        [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>Restaurant recommendations</title>",
            f"<style>{_CSS}</style>",
            "</head>",
            "<body>",
            "<main>",
            "<header>",
            "<h1>Restaurant recommendations</h1>",
            "<p>Filter the local catalog, then read a short ranked list.</p>",
            "</header>",
            _form(page),
            _outcome(page),
            "</main>",
            "<script>",
            "document.querySelector('form').addEventListener('submit', function () {",
            "  const button = this.querySelector('button');",
            "  button.disabled = true;",
            "  button.textContent = 'Finding restaurants…';",
            "});",
            "</script>",
            "</body>",
            "</html>",
        ]
    )


def _error_map(errors: list[FieldError]) -> dict[str, str]:
    return {error.field: error.message for error in errors}


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _form(page: Page) -> str:
    values = page.values
    return "\n".join(
        [
            '<form method="post" action="/">',
            _field(
                "location",
                "Location",
                _location_select(values["location"], page),
                page,
            ),
            _field(
                "budget",
                "Maximum cost (₹)",
                f'<input id="budget" name="budget" type="number" min="1" max="{MAX_COST:g}" step="1" inputmode="numeric" placeholder="800" value="{_attr(values["budget"])}" {_invalid(page, "budget")}>',
                page,
                hint="Restaurants that cost this much or less.",
            ),
            _field(
                "cuisine",
                "Cuisine",
                f'<input id="cuisine" name="cuisine" type="text" autocomplete="off" placeholder="Italian" value="{_attr(values["cuisine"])}" {_invalid(page, "cuisine")}>',
                page,
            ),
            _field(
                "min_rating",
                "Minimum rating",
                f'<input id="min_rating" name="min_rating" type="number" min="0" max="5" step="0.1" inputmode="decimal" value="{_attr(values["min_rating"])}" {_invalid(page, "min_rating")}>',
                page,
            ),
            _field(
                "notes",
                "Additional preferences",
                f'<textarea id="notes" name="notes" rows="3" placeholder="Family-friendly, quick service">{_text_content(values["notes"])}</textarea>',
                page,
                hint="Optional. These words are not used as filters.",
            ),
            '<button type="submit">Find restaurants</button>',
            "</form>",
        ]
    )


def _field(name: str, label: str, control: str, page: Page, hint: str | None = None) -> str:
    error = page.errors.get(name)
    parts = [
        f'<label for="{name}">{html.escape(label)}</label>',
        control,
    ]
    if hint:
        parts.append(f'<p class="hint">{html.escape(hint)}</p>')
    if error:
        parts.append(f'<p class="field-error" id="{name}-error">{html.escape(error)}</p>')
    described = f' aria-describedby="{name}-error"' if error else ""
    if described and "aria-describedby" not in control:
        control = control.replace(">", f"{described}>", 1)
        parts[1] = control
    return '<div class="field">\n' + "\n".join(parts) + "\n</div>"


def _location_select(current: str, page: Page) -> str:
    options = ['<option value="">Choose a location</option>']
    names = list(page.locations)
    if current and current not in names:
        names.append(current)
    for name in names:
        selected = " selected" if current == name else ""
        options.append(f'<option value="{_attr(name)}"{selected}>{html.escape(name)}</option>')
    invalid = f' {_invalid(page, "location")}'
    described = ' aria-describedby="location-error"' if page.errors.get("location") else ""
    return (
        f'<select id="location" name="location"{invalid}{described}>'
        + "".join(options)
        + "</select>"
    )


def _invalid(page: Page, field: str) -> str:
    if field not in page.errors:
        return ""
    return 'aria-invalid="true"'


def _outcome(page: Page) -> str:
    if page.status == "errors" and page.errors.get("form"):
        return f'<p class="banner" role="alert">{html.escape(page.errors["form"])}</p>'
    if page.status == "empty" and page.preference is not None:
        return _empty(page)
    if page.status == "failed":
        return (
            '<section class="failure" role="alert">'
            "<h2>Could not rank this list</h2>"
            f"<p>{html.escape(page.message or '')}</p>"
            "</section>"
        )
    if page.status in {"ranked", "unranked"}:
        return _results(page)
    return ""


def _empty(page: Page) -> str:
    preference = page.preference
    assert preference is not None
    notes = preference.notes or "none"
    widened = ""
    if page.applied_min_rating is not None and page.applied_min_rating < preference.min_rating:
        widened = f" Ratings down to {page.applied_min_rating:g} were included in the search."
    rows = [
        ("Location", preference.location),
        ("Maximum cost", _money(preference.budget)),
        ("Cuisine", preference.cuisine),
        ("Minimum rating", f"{preference.min_rating:g}"),
        ("Additional preferences", notes),
    ]
    items = "\n".join(
        f"<li><span>{html.escape(label)}</span> {html.escape(value)}</li>" for label, value in rows
    )
    return "\n".join(
        [
            '<section class="empty">',
            "<h2>Nothing matched</h2>",
            f"<p>No restaurants passed these filters. Edit them and submit again.{html.escape(widened)}</p>",
            f"<ul>{items}</ul>",
            "</section>",
        ]
    )


def _results(page: Page) -> str:
    title = "Recommendations" if page.ranked_by_model else UNRANKED_MESSAGE
    parts = ['<section class="results">', f"<h2>{html.escape(title)}</h2>"]
    if not page.ranked_by_model:
        parts.append(
            '<p class="relaxed">These restaurants match the filters and are ordered by rating. Each card includes a catalog note.</p>'
        )
    if page.rating_relaxed and page.preference is not None and page.applied_min_rating is not None:
        parts.append(
            "<p class=\"relaxed\">"
            f"Fewer than {LOW_RESULT_COUNT} restaurants matched rating "
            f"{page.preference.min_rating:g}, so this list includes ratings down to "
            f"{page.applied_min_rating:g}."
            "</p>"
        )
    if page.summary:
        parts.append(f'<p class="summary">{html.escape(page.summary)}</p>')
    for item in page.items:
        parts.append(_card(item, ranked_by_model=page.ranked_by_model))
    parts.append("</section>")
    return "\n".join(parts)


def _card(item: Recommendation, *, ranked_by_model: bool = True) -> str:
    cuisine = ", ".join(item.cuisine)
    parts = [
        '<article class="card">',
        f"<h3>{html.escape(item.name)}</h3>",
        '<p class="source">From the catalog</p>',
        "<dl>",
        f"<div><dt>Cuisine</dt><dd>{html.escape(cuisine)}</dd></div>",
        f"<div><dt>Rating</dt><dd>{item.rating:.1f}</dd></div>",
        f"<div><dt>Estimated cost</dt><dd>{html.escape(_money(item.cost))}</dd></div>",
        "</dl>",
    ]
    if item.explanation:
        source = "From the model" if ranked_by_model else "Catalog note"
        source_class = "source model" if ranked_by_model else "source"
        parts.extend(
            [
                f'<p class="{source_class}">{source}</p>',
                f'<p class="explanation">{html.escape(item.explanation)}</p>',
            ]
        )
    parts.append("</article>")
    return "\n".join(parts)


def _money(cost: float) -> str:
    if cost == int(cost):
        return f"₹{int(cost)}"
    return f"₹{cost:g}"


def _attr(value: str) -> str:
    return html.escape(value, quote=True)


def _text_content(value: str) -> str:
    return html.escape(value)


_CSS = """
:root {
  color-scheme: light;
  --ink: #1c1915;
  --muted: #5e584f;
  --line: #e4ddd2;
  --paper: #f6f3ee;
  --card: #fffcf8;
  --accent: #8c3d2a;
  --model: #f3ecdf;
  --error: #8c2f2f;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font: 16px/1.5 Georgia, "Iowan Old Style", "Palatino Linotype", serif;
}
main { max-width: 42rem; margin: 0 auto; padding: 2.5rem 1.25rem 4rem; }
header h1 { font-size: 2rem; line-height: 1.15; margin: 0 0 0.4rem; }
header p { margin: 0 0 1.5rem; color: var(--muted); }
form, .card, .empty, .failure {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 1.1rem 1.15rem 1.2rem;
}
.field { margin-bottom: 0.9rem; }
.relaxed { margin: 0.2rem 0 0.8rem; color: var(--muted); }
label { display: block; font-weight: 700; margin-bottom: 0.25rem; }
input, select, textarea {
  width: 100%;
  border: 1px solid #cfc6b8;
  border-radius: 8px;
  padding: 0.55rem 0.7rem;
  font: inherit;
  color: inherit;
  background: white;
}
textarea { resize: vertical; }
.hint { margin: 0.3rem 0 0; color: var(--muted); font-size: 0.92rem; }
.field-error, .banner, .failure p { color: var(--error); margin: 0.35rem 0 0; }
button {
  margin-top: 0.4rem;
  background: var(--accent);
  color: white;
  border: 0;
  border-radius: 999px;
  padding: 0.65rem 1.15rem;
  font: inherit;
  cursor: pointer;
}
button:disabled { opacity: 0.7; cursor: wait; }
.empty, .failure, .results { margin-top: 1.25rem; }
.empty h2, .failure h2, .results h2 { margin: 0 0 0.35rem; font-size: 1.35rem; }
.empty ul { list-style: none; padding: 0; margin: 0.8rem 0 0; }
.empty li { padding: 0.2rem 0; }
.empty span { display: inline-block; min-width: 11rem; color: var(--muted); }
.summary {
  margin: 0.4rem 0 1rem;
  padding-bottom: 0.9rem;
  border-bottom: 1px solid var(--line);
}
.card { margin: 0 0 0.8rem; }
.card h3 { margin: 0 0 0.45rem; font-size: 1.25rem; }
.source {
  margin: 0;
  color: var(--muted);
  font-size: 0.78rem;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
dl { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.6rem; margin: 0.35rem 0 0.8rem; }
dt { color: var(--muted); font-size: 0.85rem; }
dd { margin: 0; font-weight: 700; }
.source.model { margin-top: 0.2rem; }
.explanation {
  margin: 0.35rem 0 0;
  background: var(--model);
  border-radius: 8px;
  padding: 0.75rem 0.8rem;
}
@media (max-width: 640px) {
  main { padding-top: 1.5rem; }
  dl { grid-template-columns: 1fr; }
  .empty span { min-width: 0; display: block; }
}
"""
