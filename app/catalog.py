"""Local restaurant catalog built from the Hugging Face Zomato dataset.

Phase 1 only. This module loads and queries restaurants. It does not build
prompts or call a model. A later request reads data/restaurants.db and does not
download the dataset again unless a rebuild is requested.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

DATASET_ID = "ManikaSaini/zomato-restaurant-recommendation"
DATASET_REVISION = "5738e9eda2fad49ad51c6e0ed26e761d9b947133"
DATASET_SHA256 = "4b0c91c37585310d509873dc399fdf739c7d222fcf7a693e4461b23d25a9d43d"
DATASET_BYTES = 574072999
DATASET_URL = (
    "https://huggingface.co/datasets/"
    f"{DATASET_ID}/resolve/{DATASET_REVISION}/zomato.csv"
)
DOWNLOAD_TIMEOUT_SECONDS = 120
DOWNLOAD_ATTEMPTS = 3

EXPECTED_RESTAURANTS = 9492
EXPECTED_LOCATIONS = 92
EXPECTED_ID_FINGERPRINT = (
    "ee2b6bde95fe783f1f7346c2272978489418442614a0cbe02292c1eed7f36093"
)
REQUIRED_LOCATIONS = (
    "Banashankari",
    "BTM",
    "Indiranagar",
    "Koramangala 5th Block",
    "Whitefield",
)
REQUIRED_TABLE_COLUMNS = (
    "id",
    "name",
    "location",
    "location_key",
    "cuisine",
    "cost",
    "budget_band",
    "rating",
    "details",
)
ID_PATTERN = re.compile(r"^r_[0-9a-f]{16}$")

REQUIRED_COLUMNS = (
    "name",
    "location",
    "cuisines",
    "approx_cost(for two people)",
    "rate",
)

DETAIL_COLUMNS = {
    "address": "address",
    "online_order": "online_order",
    "book_table": "book_table",
    "votes": "votes",
    "phone": "phone",
    "rest_type": "rest_type",
    "dish_liked": "dish_liked",
    "listed_in(type)": "listed_in_type",
    "listed_in(city)": "listed_in_city",
}

BUDGET_BANDS = ("low", "medium", "high")
BLANK_MARKERS = {"", "nan", "none", "null", "na"}

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = ROOT / "data"


def default_data_dir() -> Path:
    configured = os.environ.get("CATALOG_DATA_DIR", "").strip()
    if configured:
        return Path(configured)
    return DEFAULT_DATA_DIR


class CatalogError(Exception):
    """The catalog is missing, or the source file is not the expected dataset."""


@dataclass(frozen=True)
class Restaurant:
    id: str
    name: str
    location: str
    cuisine: tuple[str, ...]
    cost: float
    budget_band: str
    rating: float
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "location": self.location,
            "cuisine": list(self.cuisine),
            "cost": self.cost,
            "budget_band": self.budget_band,
            "rating": self.rating,
            "details": self.details,
        }


def data_paths(data_dir: Path | None = None) -> tuple[Path, Path, Path]:
    directory = data_dir if data_dir is not None else default_data_dir()
    return directory, directory / "restaurants.db", directory / "bands.json"


def build(
    *,
    rebuild: bool = False,
    data_dir: Path | None = None,
    source: Path | None = None,
) -> dict[str, Any]:
    """Load the dataset into the local table.

    When the table and cutoffs already exist, return without reading the
    source. Pass rebuild=True to download and replace them.
    """
    directory, table_path, bands_path = data_paths(data_dir)
    official = source is None
    if table_path.exists() and bands_path.exists() and not rebuild:
        try:
            report = json.loads(bands_path.read_text(encoding="utf-8"))
            status = validate(data_dir=directory, require_expected=official)
        except (CatalogError, json.JSONDecodeError, OSError):
            if not official:
                raise
        else:
            report["status"] = "reused"
            report["restaurants"] = status["restaurants"]
            report["locations"] = status["locations"]
            report["id_fingerprint"] = status["id_fingerprint"]
            return report

    directory.mkdir(parents=True, exist_ok=True)
    source_path = source
    downloaded = False
    if source_path is None:
        source_path = directory / "_source.csv"
        _download(DATASET_URL, source_path)
        downloaded = True

    try:
        rows, counts = _read_source(source_path)
    finally:
        if downloaded and source_path.exists():
            source_path.unlink()

    bands = _budget_bands([row["cost"] for row in rows])
    ratings = [row["rating"] for row in rows]
    for row in rows:
        row["budget_band"] = _assign_band(row["cost"], bands)

    location_names = sorted({row["location"] for row in rows}, key=str.casefold)
    fingerprint = _id_fingerprint(row["id"] for row in rows)
    report = {
        "status": "built",
        "source": DATASET_ID if official else str(source),
        "stored": counts["stored"],
        "restaurants": counts["stored"],
        "locations": len(location_names),
        "dropped_missing_name_or_location": counts["dropped_missing_name_or_location"],
        "dropped_bad_rating_or_cost": counts["dropped_bad_rating_or_cost"],
        "dropped_duplicates": counts["dropped_duplicates"],
        "low_max": bands["low_max"],
        "medium_max": bands["medium_max"],
        "rating_min": min(ratings) if ratings else None,
        "rating_max": max(ratings) if ratings else None,
        "id_fingerprint": fingerprint,
    }
    if official:
        report["dataset_revision"] = DATASET_REVISION
        report["source_sha256"] = DATASET_SHA256
    _write_catalog(directory, table_path, bands_path, rows, report)
    validate(data_dir=directory, require_expected=official)
    return report


def locations(*, data_dir: Path | None = None) -> list[str]:
    """Return catalog location names for the form dropdown."""
    _, table_path, bands_path = data_paths(data_dir)
    if not table_path.exists() or not bands_path.exists():
        raise CatalogError(
            "Catalog is not built. Run: python -m app.catalog init"
        )
    connection = sqlite3.connect(table_path)
    try:
        fetched = connection.execute(
            "SELECT DISTINCT location FROM restaurants ORDER BY location COLLATE NOCASE"
        ).fetchall()
    finally:
        connection.close()
    return [row[0] for row in fetched]


def catalog_status(*, data_dir: Path | None = None) -> dict[str, int]:
    """Confirm the local table can be opened and counted."""
    status = validate(data_dir=data_dir, require_expected=True)
    return {"restaurants": status["restaurants"], "locations": status["locations"]}


def validate(
    *,
    data_dir: Path | None = None,
    require_expected: bool = True,
) -> dict[str, Any]:
    """Check that the catalog database is present, readable, and complete."""
    directory, table_path, bands_path = data_paths(data_dir)
    if not table_path.exists() or not bands_path.exists():
        raise CatalogError(
            "Catalog is not built. Run: python -m app.catalog init"
        )
    try:
        bands = json.loads(bands_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError("Catalog bands file is unreadable") from exc
    if not isinstance(bands, dict) or "low_max" not in bands or "medium_max" not in bands:
        raise CatalogError("Catalog bands file is missing budget cutoffs")

    try:
        connection = sqlite3.connect(table_path)
    except sqlite3.Error as exc:
        raise CatalogError("Catalog database is unavailable") from exc
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "restaurants" not in tables:
            raise CatalogError("Catalog database is missing the restaurants table")
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(restaurants)")
        }
        missing = [name for name in REQUIRED_TABLE_COLUMNS if name not in columns]
        if missing:
            raise CatalogError(
                "Catalog database is missing columns: " + ", ".join(missing)
            )
        restaurant_count = int(
            connection.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
        )
        location_rows = connection.execute(
            "SELECT DISTINCT location FROM restaurants ORDER BY location COLLATE NOCASE"
        ).fetchall()
        ids = [
            row[0]
            for row in connection.execute("SELECT id FROM restaurants ORDER BY id")
        ]
        blank_rows = int(
            connection.execute(
                """
                SELECT COUNT(*) FROM restaurants
                WHERE id = '' OR name = '' OR location = ''
                """
            ).fetchone()[0]
        )
    except sqlite3.Error as exc:
        raise CatalogError("Catalog database is unavailable") from exc
    finally:
        connection.close()

    names = [row[0] for row in location_rows]
    if restaurant_count < 1 or not names:
        raise CatalogError("Catalog is empty")
    if blank_rows:
        raise CatalogError("Catalog contains blank restaurant rows")
    if len(ids) != restaurant_count or len(set(ids)) != restaurant_count:
        raise CatalogError("Catalog restaurant ids are missing or duplicated")
    if any(ID_PATTERN.fullmatch(restaurant_id) is None for restaurant_id in ids):
        raise CatalogError("Catalog restaurant ids are not in the expected format")

    fingerprint = _id_fingerprint(ids)
    stored_fingerprint = bands.get("id_fingerprint")
    if stored_fingerprint and stored_fingerprint != fingerprint:
        raise CatalogError("Catalog restaurant ids do not match the stored fingerprint")

    if require_expected:
        if restaurant_count != EXPECTED_RESTAURANTS:
            raise CatalogError(
                f"Catalog restaurant count is {restaurant_count}, "
                f"expected {EXPECTED_RESTAURANTS}"
            )
        if len(names) != EXPECTED_LOCATIONS:
            raise CatalogError(
                f"Catalog location count is {len(names)}, expected {EXPECTED_LOCATIONS}"
            )
        missing_locations = [
            name
            for name in REQUIRED_LOCATIONS
            if name.casefold() not in {item.casefold() for item in names}
        ]
        if missing_locations:
            raise CatalogError(
                "Catalog is missing required locations: " + ", ".join(missing_locations)
            )
        if fingerprint != EXPECTED_ID_FINGERPRINT:
            raise CatalogError("Catalog restaurant ids do not match the expected catalog")

    return {
        "available": True,
        "data_dir": str(directory),
        "restaurants": restaurant_count,
        "locations": len(names),
        "id_fingerprint": fingerprint,
        "required_locations": list(REQUIRED_LOCATIONS) if require_expected else [],
    }


def init(
    *,
    rebuild: bool = False,
    data_dir: Path | None = None,
    source: Path | None = None,
) -> dict[str, Any]:
    """Build the catalog when needed, then validate it for serving."""
    official = source is None
    if not rebuild:
        try:
            status = validate(data_dir=data_dir, require_expected=official)
            status["status"] = "reused"
            return status
        except CatalogError:
            pass
    report = build(rebuild=True, data_dir=data_dir, source=source)
    status = validate(data_dir=data_dir, require_expected=official)
    status["status"] = report["status"]
    return status


def find(
    location: str,
    cuisine: str,
    budget_band: str | None,
    min_rating: float,
    limit: int,
    *,
    max_cost: float | None = None,
    data_dir: Path | None = None,
) -> list[Restaurant]:
    """Return restaurants matching location, cuisine, price, and rating.

    Pass max_cost to keep rows whose cost is at most that amount. Pass
    budget_band instead to keep one stored band. Location match is
    case-insensitive equality on the normalized location. Cuisine matches
    when any cuisine token contains the requested text. Results are ordered
    by rating descending. This function never downloads.
    """
    location_key = _match_key(location)
    cuisine_queries = [
        _match_key(part) for part in str(cuisine or "").split(",") if _match_key(part)
    ]
    if not location_key:
        raise ValueError("location is required")
    max_cost_value: float | None = None
    if max_cost is not None:
        if isinstance(max_cost, bool):
            raise ValueError("max_cost must be a number greater than 0")
        try:
            max_cost_value = float(max_cost)
        except (TypeError, ValueError) as exc:
            raise ValueError("max_cost must be a number greater than 0") from exc
        if not math.isfinite(max_cost_value) or max_cost_value <= 0:
            raise ValueError("max_cost must be a number greater than 0")
    elif budget_band not in BUDGET_BANDS:
        raise ValueError("budget_band must be low, medium, or high")
    try:
        min_rating_value = float(min_rating)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_rating must be a number") from exc
    if not math.isfinite(min_rating_value):
        raise ValueError("min_rating must be a number")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")

    _, table_path, bands_path = data_paths(data_dir)
    if not table_path.exists() or not bands_path.exists():
        raise CatalogError(
            "Catalog is not built. Run: python -m app.catalog init"
        )

    if max_cost_value is None:
        query = """
            SELECT id, name, location, cuisine, cost, budget_band, rating, details
            FROM restaurants
            WHERE location_key = ? AND budget_band = ? AND rating >= ?
        """
        parameters: tuple[Any, ...] = (location_key, budget_band, min_rating_value)
    else:
        query = """
            SELECT id, name, location, cuisine, cost, budget_band, rating, details
            FROM restaurants
            WHERE location_key = ? AND cost <= ? AND rating >= ?
        """
        parameters = (location_key, max_cost_value, min_rating_value)
    connection = sqlite3.connect(table_path)
    try:
        connection.row_factory = sqlite3.Row
        fetched = connection.execute(query, parameters).fetchall()
    finally:
        connection.close()

    matches: list[Restaurant] = []
    for record in fetched:
        tokens = tuple(json.loads(record["cuisine"]))
        if cuisine_queries and not any(
            _cuisine_matches(tokens, cuisine_query) for cuisine_query in cuisine_queries
        ):
            continue
        matches.append(
            Restaurant(
                id=record["id"],
                name=record["name"],
                location=record["location"],
                cuisine=tokens,
                cost=record["cost"],
                budget_band=record["budget_band"],
                rating=record["rating"],
                details=json.loads(record["details"]),
            )
        )
    matches.sort(key=lambda row: (-row.rating, row.name.casefold(), row.id))
    return matches[:limit]


def _download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "restaurant-catalog/1.0"})
    last_error: Exception | None = None
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        digest = hashlib.sha256()
        total = 0
        tmp_path = destination.with_suffix(destination.suffix + ".tmp")
        try:
            print(
                f"Downloading {DATASET_ID}@{DATASET_REVISION[:12]} "
                f"(attempt {attempt}/{DOWNLOAD_ATTEMPTS})",
                flush=True,
            )
            with urllib.request.urlopen(
                request, timeout=DOWNLOAD_TIMEOUT_SECONDS
            ) as response, tmp_path.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    total += len(chunk)
                    if total % (20 * 1024 * 1024) < 1024 * 1024:
                        print(f"  {total // (1024 * 1024)} MB", flush=True)
            if total != DATASET_BYTES:
                raise CatalogError(
                    f"Downloaded dataset size is {total} bytes, expected {DATASET_BYTES}"
                )
            if digest.hexdigest() != DATASET_SHA256:
                raise CatalogError("Downloaded dataset checksum does not match the pinned source")
            tmp_path.replace(destination)
            print(f"Downloaded {total // (1024 * 1024)} MB", flush=True)
            return
        except (OSError, CatalogError) as exc:
            last_error = exc
            if tmp_path.exists():
                tmp_path.unlink()
            if destination.exists():
                destination.unlink()
            if attempt == DOWNLOAD_ATTEMPTS:
                break
            print(f"Download failed: {exc}", flush=True)
    raise CatalogError(f"Could not download the pinned catalog source: {last_error}")


def _read_source(path: Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    _raise_csv_field_limit()
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with path.open(newline="", encoding=encoding) as handle:
                return _collect_rows(csv.DictReader(handle))
        except UnicodeDecodeError as exc:
            last_error = exc
    assert last_error is not None
    raise CatalogError(f"Could not read {path.name} as text") from last_error


def _collect_rows(
    reader: csv.DictReader,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    fieldnames = list(reader.fieldnames or [])
    if fieldnames and fieldnames[0].startswith("\ufeff"):
        fieldnames[0] = fieldnames[0].removeprefix("\ufeff")
        reader.fieldnames = fieldnames
    missing = [name for name in REQUIRED_COLUMNS if name not in fieldnames]
    if missing:
        raise CatalogError(
            "Dataset is missing required columns: " + ", ".join(missing)
        )

    counts = {
        "source_rows": 0,
        "dropped_missing_name_or_location": 0,
        "dropped_bad_rating_or_cost": 0,
        "dropped_duplicates": 0,
        "stored": 0,
    }
    best: dict[str, dict[str, Any]] = {}
    for raw in reader:
        counts["source_rows"] += 1
        parsed = _parse_row(raw)
        if parsed is None:
            if _missing_name_or_location(raw):
                counts["dropped_missing_name_or_location"] += 1
            else:
                counts["dropped_bad_rating_or_cost"] += 1
            continue
        current = best.get(parsed["identity"])
        if current is None:
            best[parsed["identity"]] = parsed
            continue
        counts["dropped_duplicates"] += 1
        if (parsed["votes"], parsed["rating"]) > (current["votes"], current["rating"]):
            best[parsed["identity"]] = parsed

    rows = list(best.values())
    counts["stored"] = len(rows)
    return rows, counts


def _parse_row(raw: Mapping[str, str | None]) -> dict[str, Any] | None:
    if _missing_name_or_location(raw):
        return None
    cost = _parse_cost(raw.get("approx_cost(for two people)"))
    rating = _parse_rating(raw.get("rate"))
    if cost is None or rating is None:
        return None

    name = _display_text(raw.get("name"))
    location = _display_text(raw.get("location"))
    address = _display_text(raw.get("address"))
    name_key = _match_key(name)
    location_key = _match_key(location)
    address_key = _match_key(address)
    votes = _parse_votes(raw.get("votes"))
    return {
        "identity": f"{name_key}|{location_key}|{address_key}",
        "id": _restaurant_id(name_key, location_key, address_key),
        "name": name,
        "location": location,
        "location_key": location_key,
        "cuisine": _split_cuisines(raw.get("cuisines")),
        "cost": cost,
        "rating": rating,
        "votes": votes,
        "details": _details(raw, votes),
    }


def _missing_name_or_location(raw: Mapping[str, str | None]) -> bool:
    return _is_blank(raw.get("name")) or _is_blank(raw.get("location"))


def _details(raw: Mapping[str, str | None], votes: int) -> dict[str, Any]:
    details: dict[str, Any] = {}
    for source_name, key in DETAIL_COLUMNS.items():
        if key == "votes":
            details["votes"] = votes
            continue
        if _is_blank(raw.get(source_name)):
            continue
        details[key] = _display_text(raw.get(source_name))
    return details


def _write_catalog(
    directory: Path,
    table_path: Path,
    bands_path: Path,
    rows: Iterable[dict[str, Any]],
    report: dict[str, Any],
) -> None:
    tmp_table = directory / "restaurants.db.tmp"
    tmp_bands = directory / "bands.json.tmp"
    try:
        _write_table(tmp_table, rows)
        tmp_bands.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        tmp_table.replace(table_path)
        tmp_bands.replace(bands_path)
    finally:
        if tmp_table.exists():
            tmp_table.unlink()
        if tmp_bands.exists():
            tmp_bands.unlink()


def _write_table(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE restaurants (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                location TEXT NOT NULL,
                location_key TEXT NOT NULL,
                cuisine TEXT NOT NULL,
                cost REAL NOT NULL,
                budget_band TEXT NOT NULL,
                rating REAL NOT NULL,
                details TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX idx_restaurants_lookup
            ON restaurants (location_key, budget_band, rating)
            """
        )
        connection.executemany(
            """
            INSERT INTO restaurants (
                id, name, location, location_key, cuisine, cost, budget_band, rating, details
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    row["id"],
                    row["name"],
                    row["location"],
                    row["location_key"],
                    json.dumps(list(row["cuisine"])),
                    row["cost"],
                    row["budget_band"],
                    row["rating"],
                    json.dumps(row["details"], sort_keys=True),
                )
                for row in rows
            ),
        )
        connection.commit()
    finally:
        connection.close()


def _budget_bands(costs: list[float]) -> dict[str, float]:
    if not costs:
        raise CatalogError("No restaurants left after cleaning the dataset")
    ordered = sorted(costs)
    return {
        "low_max": _quantile(ordered, 1 / 3),
        "medium_max": _quantile(ordered, 2 / 3),
    }


def _quantile(ordered: list[float], fraction: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _assign_band(cost: float, bands: Mapping[str, float]) -> str:
    if cost <= bands["low_max"]:
        return "low"
    if cost <= bands["medium_max"]:
        return "medium"
    return "high"


def _restaurant_id(name_key: str, location_key: str, address_key: str) -> str:
    digest = hashlib.sha256(
        f"{name_key}|{location_key}|{address_key}".encode("utf-8")
    ).hexdigest()
    return f"r_{digest[:16]}"


def _id_fingerprint(ids: Iterable[str]) -> str:
    payload = "\n".join(sorted(ids))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _split_cuisines(value: str | None) -> tuple[str, ...]:
    if _is_blank(value):
        return ()
    tokens = []
    for part in str(value).split(","):
        token = _display_text(part)
        if token:
            tokens.append(token)
    return tuple(tokens)


def _cuisine_matches(tokens: tuple[str, ...], cuisine_query: str) -> bool:
    return any(cuisine_query in _match_key(token) for token in tokens)


def _parse_cost(value: str | None) -> float | None:
    if _is_blank(value):
        return None
    text = str(value).strip().replace(",", "").replace("₹", "")
    try:
        number = float(text)
    except ValueError:
        return None
    if number < 0 or not math.isfinite(number):
        return None
    return number


def _parse_rating(value: str | None) -> float | None:
    if _is_blank(value):
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", str(value))
    if match is None:
        return None
    number = float(match.group(1))
    if not math.isfinite(number):
        return None
    return number


def _parse_votes(value: str | None) -> int:
    if _is_blank(value):
        return 0
    text = str(value).strip().replace(",", "")
    try:
        return int(float(text))
    except ValueError:
        return 0


def _is_blank(value: str | None) -> bool:
    if value is None:
        return True
    return str(value).strip().casefold() in BLANK_MARKERS


def _display_text(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _match_key(value: str | None) -> str:
    return _display_text(value).casefold()


def _raise_csv_field_limit() -> None:
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


def _print_report(report: dict[str, Any]) -> None:
    print(json.dumps(report, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.catalog")
    subcommands = parser.add_subparsers(dest="command", required=True)

    build_parser = subcommands.add_parser("build", help="Create the local catalog")
    init_parser = subcommands.add_parser(
        "init", help="Build the catalog if needed and validate it"
    )
    validate_parser = subcommands.add_parser(
        "validate", help="Check catalog availability, counts, and location coverage"
    )
    for command_parser in (build_parser, init_parser, validate_parser):
        command_parser.add_argument(
            "--data-dir",
            type=Path,
            default=None,
            help="Catalog directory. Defaults to CATALOG_DATA_DIR or ./data",
        )
    build_parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Download the dataset again and replace the local table",
    )
    init_parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Download the dataset again and replace the local table",
    )
    build_parser.add_argument("--source", type=Path, default=None)
    init_parser.add_argument("--source", type=Path, default=None)

    find_parser = subcommands.add_parser("find", help="Query the local catalog")
    find_parser.add_argument("--location", required=True)
    find_parser.add_argument("--cuisine", required=True)
    find_parser.add_argument("--budget", required=True, choices=BUDGET_BANDS)
    find_parser.add_argument("--min-rating", required=True, type=float)
    find_parser.add_argument("--limit", type=int, default=15)

    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            _print_report(
                build(rebuild=args.rebuild, data_dir=args.data_dir, source=args.source)
            )
            return 0
        if args.command == "init":
            _print_report(
                init(rebuild=args.rebuild, data_dir=args.data_dir, source=args.source)
            )
            return 0
        if args.command == "validate":
            _print_report(validate(data_dir=args.data_dir, require_expected=True))
            return 0
        rows = find(
            args.location,
            args.cuisine,
            args.budget,
            args.min_rating,
            args.limit,
        )
    except (CatalogError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if not rows:
        print("No restaurants matched.")
        return 0
    for row in rows:
        cuisines = ", ".join(row.cuisine)
        print(
            f"{row.id}  {row.name}  {row.location}  {cuisines}  "
            f"rating {row.rating:g}  cost {row.cost:g}  {row.budget_band}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
