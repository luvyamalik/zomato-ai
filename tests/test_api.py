import unittest

from app.api import locations_payload, recommend_payload
from app.catalog import Restaurant
from app.preferences import Preference
from source.phase3.retrieve import RetrieveError, Shortlist
from source.phase4.rank import UNRANKED_MESSAGE, Recommendation, Recommendations, rank


def restaurant(row_id: str, name: str) -> Restaurant:
    return Restaurant(
        id=row_id,
        name=name,
        location="Indiranagar",
        cuisine=("Ice Cream", "Desserts"),
        cost=400,
        budget_band="medium",
        rating=4.9,
        details={"address": "100 Feet Road, Indiranagar", "rest_type": "Dessert Parlor"},
    )


class ApiTests(unittest.TestCase):
    def test_locations_payload_lists_catalog_names(self) -> None:
        payload = locations_payload(("Indiranagar", "Banashankari"))
        self.assertEqual(payload["locations"], ["Indiranagar", "Banashankari"])

    def test_field_errors_do_not_call_retrieve(self) -> None:
        called: list[str] = []

        def prepare_fn(preference: Preference) -> Shortlist:
            called.append("prepare")
            return Shortlist(preference=preference, rows=(), empty=True)

        status, payload = recommend_payload(
            {"location": "", "budget": "800", "cuisine": "Italian", "min_rating": "4", "notes": ""},
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: called.append("rank"),
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["status"], "errors")
        self.assertIn("location", payload["errors"])
        self.assertEqual(called, [])

    def test_ranked_cards_keep_catalog_fields(self) -> None:
        row = restaurant("r1", "Milano Ice Cream")

        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(
                preference=preference,
                rows=(row,),
                empty=False,
                prompt="secret prompt",
                groq_reply='{"ranking":[]}',
            )

        def rank_fn(shortlist: Shortlist) -> Recommendations:
            return Recommendations(
                items=(
                    Recommendation(
                        id=row.id,
                        name=row.name,
                        cuisine=row.cuisine,
                        rating=row.rating,
                        cost=row.cost,
                        explanation="Best rating on this shortlist.",
                    ),
                ),
                summary="Milano leads the short list.",
            )

        status, payload = recommend_payload(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "quick service",
            },
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=rank_fn,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ranked")
        self.assertEqual(payload["summary"], "Milano leads the short list.")
        card = payload["items"][0]
        self.assertEqual(card["name"], "Milano Ice Cream")
        self.assertEqual(card["cost"], 400)
        self.assertEqual(card["location"], "Indiranagar")
        self.assertEqual(card["address"], "100 Feet Road, Indiranagar")
        self.assertNotIn("secret prompt", str(payload))
        self.assertNotIn("groq_reply", payload)

    def test_empty_match_skips_rank(self) -> None:
        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(preference=preference, rows=(), empty=True, applied_min_rating=4.0)

        status, payload = recommend_payload(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Italian",
                "min_rating": "4",
                "notes": "",
            },
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: self.fail("rank should not run"),
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "empty")
        self.assertEqual(payload["items"], [])

    def test_unparseable_reply_falls_back_to_catalog_cards(self) -> None:
        row = restaurant("r1", "Milano Ice Cream")

        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(preference=preference, rows=(row,), empty=False, groq_reply="nope")

        status, payload = recommend_payload(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "",
            },
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=rank,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "unranked")
        self.assertEqual(payload["message"], UNRANKED_MESSAGE)
        self.assertFalse(payload["ranked_by_model"])
        self.assertEqual(payload["items"][0]["name"], "Milano Ice Cream")
        self.assertEqual(payload["items"][0]["cost"], 400)
        self.assertIn("Milano Ice Cream", payload["items"][0]["explanation"])
        self.assertIn("catalog facts only", payload["items"][0]["explanation"])

    def test_missing_reply_falls_back_to_catalog_cards(self) -> None:
        row = restaurant("r1", "Milano Ice Cream")

        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(
                preference=preference,
                rows=(row,),
                empty=False,
                groq_reply=None,
                groq_error="Groq request failed with status 429",
            )

        status, payload = recommend_payload(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "",
            },
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=rank,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "unranked")
        self.assertEqual(payload["items"][0]["rating"], 4.9)
        self.assertIn("rated 4.9", payload["items"][0]["explanation"])
        self.assertIn("Dessert Parlor", payload["items"][0]["explanation"])

    def test_retrieve_failure_is_reported(self) -> None:
        def prepare_fn(preference: Preference) -> Shortlist:
            raise RetrieveError("Groq request failed with status 404")

        status, payload = recommend_payload(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "",
            },
            catalog_locations=("Indiranagar",),
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: self.fail("rank should not run"),
        )
        self.assertEqual(status, 502)
        self.assertEqual(payload["status"], "failed")
        self.assertIn("404", payload["message"])


if __name__ == "__main__":
    unittest.main()
