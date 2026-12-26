import csv
import json
import os
import tempfile
import unittest
from pathlib import Path

from app.catalog import (
    EXPECTED_ID_FINGERPRINT,
    EXPECTED_LOCATIONS,
    EXPECTED_RESTAURANTS,
    CatalogError,
    build,
    catalog_status,
    default_data_dir,
    find,
    init,
    locations,
    validate,
)


HEADER = [
    "name",
    "location",
    "address",
    "cuisines",
    "approx_cost(for two people)",
    "rate",
    "votes",
    "online_order",
    "book_table",
    "phone",
    "rest_type",
    "dish_liked",
    "listed_in(type)",
    "listed_in(city)",
]


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)


def sample_rows() -> list[dict[str, str]]:
    def row(**overrides: str) -> dict[str, str]:
        base = {column: "" for column in HEADER}
        base.update(
            {
                "online_order": "Yes",
                "book_table": "No",
                "rest_type": "Casual Dining",
                "listed_in(type)": "Delivery",
                "listed_in(city)": "Banashankari",
            }
        )
        base.update(overrides)
        return base

    return [
        row(
            name="Jalsa",
            location=" Banashankari ",
            address="21st Main",
            cuisines="North Indian, Mughlai, Chinese",
            **{"approx_cost(for two people)": "800", "rate": "4.1/5", "votes": "775"},
            dish_liked="Pasta",
        ),
        row(
            name="Jalsa",
            location="Banashankari",
            address="21st Main",
            cuisines="North Indian, Chinese",
            **{"approx_cost(for two people)": "800", "rate": "3.9/5", "votes": "10"},
        ),
        row(
            name="Cheap Bites",
            location="banashankari",
            address="1st Cross",
            cuisines="Chinese",
            **{"approx_cost(for two people)": "100", "rate": "3.5 /5", "votes": "20"},
        ),
        row(
            name="Mid Place",
            location="Indiranagar",
            address="100 Feet Road",
            cuisines="Italian",
            **{"approx_cost(for two people)": "1,200", "rate": "4.4/5", "votes": "50"},
        ),
        row(
            name="Pricey",
            location="Indiranagar",
            address="HAL",
            cuisines="Italian, Continental",
            **{"approx_cost(for two people)": "2000", "rate": "4.8/5", "votes": "90"},
        ),
        row(
            name="",
            location="Indiranagar",
            address="Nowhere",
            cuisines="Thai",
            **{"approx_cost(for two people)": "500", "rate": "4.0/5"},
        ),
        row(
            name="New Spot",
            location="Indiranagar",
            address="CMH",
            cuisines="Thai",
            **{"approx_cost(for two people)": "500", "rate": "NEW"},
        ),
    ]


class CatalogTests(unittest.TestCase):
    def test_build_cleans_and_find_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / "zomato.csv"
            write_csv(source, sample_rows())
            report = build(data_dir=directory / "data", source=source)

            self.assertEqual(report["status"], "built")
            self.assertEqual(report["stored"], 4)
            self.assertEqual(report["dropped_missing_name_or_location"], 1)
            self.assertEqual(report["dropped_bad_rating_or_cost"], 1)
            self.assertEqual(report["dropped_duplicates"], 1)
            self.assertLess(report["low_max"], report["medium_max"])

            rows = find(
                "BANASHANKARI",
                "chinese",
                "low",
                3.0,
                10,
                data_dir=directory / "data",
            )
            self.assertGreaterEqual(len(rows), 1)
            self.assertTrue(all(row.location.casefold() == "banashankari" for row in rows))
            self.assertTrue(all(row.budget_band == "low" for row in rows))
            self.assertTrue(all(row.rating >= 3.0 for row in rows))
            self.assertTrue(
                all(any("chinese" in cuisine.casefold() for cuisine in row.cuisine) for row in rows)
            )
            jalsa = next(row for row in rows if row.name == "Jalsa")
            self.assertEqual(jalsa.rating, 4.1)
            self.assertEqual(jalsa.cuisine, ("North Indian", "Mughlai", "Chinese"))
            self.assertEqual(jalsa.details["votes"], 775)
            self.assertEqual(jalsa.details["dish_liked"], "Pasta")
            self.assertNotIn("phone", jalsa.details)
            self.assertTrue(jalsa.id.startswith("r_"))

            costs = [100.0, 800.0, 1200.0, 2000.0]
            ordered = sorted(costs)
            self.assertEqual(report["low_max"], ordered[1])
            self.assertEqual(report["medium_max"], ordered[2])

            source.unlink()
            reused = build(data_dir=directory / "data", source=source)
            self.assertEqual(reused["status"], "reused")
            self.assertEqual(reused["stored"], 4)

            again = find(
                "Indiranagar",
                "Italian",
                "high",
                4.5,
                5,
                data_dir=directory / "data",
            )
            self.assertEqual([row.name for row in again], ["Pricey"])
            self.assertEqual(again[0].cost, 2000)
            self.assertIn("Indiranagar", locations(data_dir=directory / "data"))
            within_budget = find(
                "Indiranagar",
                "Italian",
                None,
                0,
                5,
                max_cost=1500,
                data_dir=directory / "data",
            )
            self.assertEqual([row.name for row in within_budget], ["Mid Place"])
            self.assertTrue(all(row.cost <= 1500 for row in within_budget))

    def test_missing_column_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / "zomato.csv"
            source.write_text("name,location\nA,B\n", encoding="utf-8")
            with self.assertRaises(CatalogError):
                build(data_dir=directory / "data", source=source)

    def test_find_requires_a_built_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CatalogError):
                find("Banashankari", "Chinese", "low", 4, 5, data_dir=Path(tmp))

    def test_catalog_data_dir_can_come_from_the_environment(self) -> None:
        previous = os.environ.get("CATALOG_DATA_DIR")
        os.environ["CATALOG_DATA_DIR"] = "/data"
        try:
            self.assertEqual(default_data_dir(), Path("/data"))
        finally:
            if previous is None:
                os.environ.pop("CATALOG_DATA_DIR", None)
            else:
                os.environ["CATALOG_DATA_DIR"] = previous

    def test_bands_file_sits_beside_the_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "data"
            source = Path(tmp) / "zomato.csv"
            write_csv(source, sample_rows())
            build(data_dir=directory, source=source)
            stored = json.loads((directory / "bands.json").read_text(encoding="utf-8"))
            self.assertIn("low_max", stored)
            self.assertIn("medium_max", stored)
            self.assertTrue((directory / "restaurants.db").exists())

    def test_rebuild_keeps_the_same_restaurant_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "data"
            source = Path(tmp) / "zomato.csv"
            write_csv(source, sample_rows())
            build(data_dir=directory, source=source)
            first = find(
                "Indiranagar",
                "Italian",
                None,
                0,
                10,
                max_cost=5000,
                data_dir=directory,
            )
            first_ids = {row.name: row.id for row in first}
            rebuilt = build(rebuild=True, data_dir=directory, source=source)
            second = find(
                "Indiranagar",
                "Italian",
                None,
                0,
                10,
                max_cost=5000,
                data_dir=directory,
            )
            self.assertEqual(rebuilt["status"], "built")
            self.assertEqual({row.name: row.id for row in second}, first_ids)
            self.assertTrue(all(row.id.startswith("r_") for row in second))

    def test_validate_rejects_a_missing_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CatalogError):
                validate(data_dir=Path(tmp), require_expected=False)

    def test_validate_checks_sample_catalog_availability(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "data"
            source = Path(tmp) / "zomato.csv"
            write_csv(source, sample_rows())
            build(data_dir=directory, source=source)
            status = validate(data_dir=directory, require_expected=False)
            self.assertTrue(status["available"])
            self.assertEqual(status["restaurants"], 4)
            self.assertEqual(status["locations"], 3)
            with self.assertRaises(CatalogError):
                validate(data_dir=directory, require_expected=True)

    def test_init_reuses_a_valid_sample_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "data"
            source = Path(tmp) / "zomato.csv"
            write_csv(source, sample_rows())
            build(data_dir=directory, source=source)
            source.unlink()
            report = init(data_dir=directory, source=source)
            self.assertEqual(report["status"], "reused")
            self.assertEqual(report["restaurants"], 4)
            self.assertEqual(report["locations"], 3)

    def test_live_catalog_matches_expected_counts_and_ids(self) -> None:
        status = validate()
        self.assertTrue(status["available"])
        self.assertEqual(status["restaurants"], EXPECTED_RESTAURANTS)
        self.assertEqual(status["locations"], EXPECTED_LOCATIONS)
        self.assertEqual(status["id_fingerprint"], EXPECTED_ID_FINGERPRINT)
        self.assertEqual(catalog_status()["restaurants"], EXPECTED_RESTAURANTS)
        names = {name.casefold() for name in locations()}
        self.assertIn("indiranagar", names)
        self.assertIn("banashankari", names)
        reused = init()
        self.assertEqual(reused["status"], "reused")
        self.assertEqual(reused["restaurants"], EXPECTED_RESTAURANTS)


if __name__ == "__main__":
    unittest.main()
