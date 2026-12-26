import ast
import unittest
from pathlib import Path

from app.preferences import FieldError, Preference, parse


def fields(**overrides: object) -> dict[str, object]:
    raw: dict[str, object] = {
        "location": "Indiranagar",
        "budget": 800,
        "cuisine": "Italian",
        "min_rating": 4,
        "notes": "family-friendly",
    }
    raw.update(overrides)
    return raw


class PreferenceTests(unittest.TestCase):
    def test_valid_submission_returns_a_preference(self) -> None:
        result = parse(
            fields(
                location="  Indiranagar  ",
                budget="  800 ",
                cuisine=" Italian ",
                min_rating="4.5",
                notes="  quick   service ",
            )
        )
        self.assertIsInstance(result, Preference)
        assert isinstance(result, Preference)
        self.assertEqual(result.location, "Indiranagar")
        self.assertEqual(result.budget, 800)
        self.assertEqual(result.cuisine, "Italian")
        self.assertEqual(result.min_rating, 4.5)
        self.assertEqual(result.notes, "quick service")

    def test_empty_location_returns_an_error(self) -> None:
        result = parse(fields(location="   "))
        self.assertIsInstance(result, list)
        assert isinstance(result, list)
        self.assertEqual([error.field for error in result], ["location"])

    def test_budget_must_be_a_positive_cost(self) -> None:
        result = parse(fields(budget="luxury"))
        self.assertIsInstance(result, list)
        assert isinstance(result, list)
        self.assertEqual(result[0].field, "budget")
        zero = parse(fields(budget="0"))
        assert isinstance(zero, list)
        self.assertEqual(zero[0].field, "budget")

    def test_several_invalid_fields_are_all_reported(self) -> None:
        result = parse(fields(location="", budget="", cuisine="", min_rating="", notes=""))
        assert isinstance(result, list)
        self.assertEqual([error.field for error in result], ["location"])
        self.assertNotIsInstance(result, Preference)

    def test_notes_are_optional(self) -> None:
        result = parse(fields(notes=""))
        assert isinstance(result, Preference)
        self.assertIsNone(result.notes)

    def test_rating_must_sit_on_the_five_point_scale(self) -> None:
        self.assertIsInstance(parse(fields(min_rating=0)), Preference)
        self.assertIsInstance(parse(fields(min_rating=5)), Preference)
        low = parse(fields(min_rating=-0.1))
        high = parse(fields(min_rating=5.1))
        text = parse(fields(min_rating="NEW"))
        assert isinstance(low, list) and isinstance(high, list) and isinstance(text, list)
        self.assertTrue(all(error.field == "min_rating" for error in low + high + text))

    def test_location_is_not_limited_to_example_cities(self) -> None:
        result = parse(fields(location="Koramangala 5th Block", cuisine="Momos"))
        assert isinstance(result, Preference)
        self.assertEqual(result.location, "Koramangala 5th Block")
        self.assertEqual(result.cuisine, "Momos")

    def test_location_must_be_one_of_the_catalog_names(self) -> None:
        catalog = ("Indiranagar", "Banashankari")
        result = parse(fields(location="indiranagar"), locations=catalog)
        assert isinstance(result, Preference)
        self.assertEqual(result.location, "Indiranagar")
        rejected = parse(fields(location="Nowhere"), locations=catalog)
        assert isinstance(rejected, list)
        self.assertEqual(
            rejected[0],
            FieldError("location", "location must be one of the catalog locations"),
        )

    def test_module_does_not_import_catalog_or_a_model(self) -> None:
        source = Path("app/preferences.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        self.assertFalse(any("catalog" in name or "openai" in name or "rank" in name for name in imported))


if __name__ == "__main__":
    unittest.main()
