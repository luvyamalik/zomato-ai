import json
import unittest

from app.catalog import Restaurant
from app.preferences import Preference
from source.phase3.retrieve import Shortlist
from source.phase4.rank import rank


def restaurant(
    row_id: str,
    name: str,
    rating: float,
    cost: float,
    cuisine: tuple[str, ...] = ("Italian",),
) -> Restaurant:
    return Restaurant(
        id=row_id,
        name=name,
        location="Indiranagar",
        cuisine=cuisine,
        cost=cost,
        budget_band="low",
        rating=rating,
        details={"votes": "40"},
    )


def shortlist(*rows: Restaurant, reply: str | None) -> Shortlist:
    return Shortlist(
        preference=Preference("Indiranagar", 800, "Italian", 4, "family-friendly"),
        rows=tuple(rows),
        empty=not rows,
        groq_reply=reply,
    )


class RankTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pricey = restaurant("r_pricey", "Pricey Italian", 4.8, 800)
        self.also = restaurant("r_also", "Also Italian", 4.2, 500)
        self.cheap = restaurant("r_cheap", "Cheap Italian", 3.9, 300)

    def test_order_explanations_and_catalog_fields(self) -> None:
        reply = json.dumps(
            {
                "ranking": [
                    {
                        "id": "r_also",
                        "explanation": "A cozy room. The model claims rating 1.0 and cost 9999.",
                    },
                    {
                        "id": "r_pricey",
                        "explanation": "Higher rating and still inside the filtered list.",
                    },
                ],
                "summary": "Also Italian is the softer pick.",
            }
        )
        result = rank(shortlist(self.pricey, self.also, reply=reply))
        self.assertEqual([item.id for item in result.items], ["r_also", "r_pricey"])
        self.assertEqual(result.summary, "Also Italian is the softer pick.")
        first = result.items[0]
        self.assertEqual(first.name, "Also Italian")
        self.assertEqual(first.cuisine, ("Italian",))
        self.assertEqual(first.rating, 4.2)
        self.assertEqual(first.cost, 500)
        self.assertIn("cost 9999", first.explanation)

    def test_unknown_and_duplicate_ids_are_dropped(self) -> None:
        reply = json.dumps(
            {
                "ranking": [
                    {"id": "r_invented", "explanation": "This restaurant is not in the filter."},
                    {"id": "r_cheap", "explanation": "Lowest cost of the three."},
                    {"id": "r_cheap", "explanation": "Repeated id."},
                    {"id": "r_pricey", "explanation": "Best rating."},
                    "not-an-item",
                    {"id": "r_also", "explanation": "   "},
                ]
            }
        )
        result = rank(shortlist(self.pricey, self.also, self.cheap, reply=reply))
        self.assertEqual([item.id for item in result.items], ["r_cheap", "r_pricey"])
        self.assertIsNone(result.summary)
        self.assertTrue(all(item.explanation.strip() for item in result.items))

    def test_blank_summary_is_omitted(self) -> None:
        reply = json.dumps(
            {
                "ranking": [{"id": "r_pricey", "explanation": "Best rating in the shortlist."}],
                "summary": "   ",
            }
        )
        result = rank(shortlist(self.pricey, reply=reply))
        self.assertIsNone(result.summary)
        self.assertEqual(result.items[0].name, "Pricey Italian")

    def test_prose_falls_back_to_rating_order(self) -> None:
        result = rank(shortlist(self.pricey, self.also, reply="Pricey Italian is the best choice."))
        self._assert_fallback(result, ["r_pricey", "r_also"])

    def test_no_surviving_ids_falls_back_to_rating_order(self) -> None:
        reply = json.dumps(
            {"ranking": [{"id": "r_missing", "explanation": "Not in the shortlist."}]}
        )
        result = rank(shortlist(self.pricey, self.also, reply=reply))
        self._assert_fallback(result, ["r_pricey", "r_also"])

    def test_missing_reply_falls_back_to_rating_order(self) -> None:
        result = rank(shortlist(self.also, self.pricey, reply=None))
        self._assert_fallback(result, ["r_also", "r_pricey"])

    def test_partial_ranking_does_not_backfill(self) -> None:
        reply = json.dumps(
            {
                "ranking": [
                    {"id": "r_also", "explanation": "Fits the notes."},
                    {"id": "r_invented", "explanation": "Not in the filter."},
                ]
            }
        )
        result = rank(shortlist(self.pricey, self.also, self.cheap, reply=reply))
        self.assertTrue(result.ranked_by_model)
        self.assertEqual([item.id for item in result.items], ["r_also"])
        self.assertEqual(result.items[0].name, "Also Italian")

    def _assert_fallback(self, result, ids: list[str]) -> None:
        self.assertFalse(result.ranked_by_model)
        self.assertIsNone(result.summary)
        self.assertEqual([item.id for item in result.items], ids)
        self.assertTrue(all(item.explanation.strip() for item in result.items))
        self.assertTrue(all("catalog facts only" in item.explanation for item in result.items))
        self.assertTrue(all(item.name in item.explanation for item in result.items))
        self.assertTrue(all("Indiranagar" in item.explanation for item in result.items))
        self.assertTrue(all(item.name for item in result.items))


if __name__ == "__main__":
    unittest.main()
