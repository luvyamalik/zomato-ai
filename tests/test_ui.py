import unittest

from app.catalog import Restaurant
from app.preferences import Preference
from app.ui import build_page, render_page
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
        details={},
    )


class PageTests(unittest.TestCase):
    def test_field_errors_do_not_call_retrieve(self) -> None:
        called: list[str] = []

        def prepare_fn(preference: Preference) -> Shortlist:
            called.append("prepare")
            return Shortlist(preference=preference, rows=(), empty=True)

        page = build_page(
            {"location": "", "budget": "800", "cuisine": "Italian", "min_rating": "4", "notes": ""},
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: called.append("rank"),
        )
        self.assertEqual(page.status, "errors")
        self.assertIn("location", page.errors)
        self.assertEqual(called, [])
        html = render_page(page)
        self.assertIn("location is required", html)
        self.assertNotIn("Recommendations", html)

    def test_empty_match_shows_the_preference(self) -> None:
        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(preference=preference, rows=(), empty=True)

        page = build_page(
            {
                "location": "Nowhere",
                "budget": "800",
                "cuisine": "Italian",
                "min_rating": "4",
                "notes": "",
            },
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: self.fail("rank should not run"),
        )
        self.assertEqual(page.status, "empty")
        html = render_page(page)
        self.assertIn("Nothing matched", html)
        self.assertIn("Nowhere", html)
        self.assertIn('value="Nowhere"', html)
        self.assertNotIn("Recommendations", html)

    def test_ranked_cards_keep_catalog_fields_and_the_explanation(self) -> None:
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
                        explanation="Best rating, and the model mentions cost 9999.",
                    ),
                ),
                summary="Milano leads the short list.",
            )

        page = build_page(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "quick service",
            },
            prepare_fn=prepare_fn,
            rank_fn=rank_fn,
        )
        self.assertEqual(page.status, "ranked")
        html = render_page(page)
        self.assertIn("Milano Ice Cream", html)
        self.assertIn("Ice Cream, Desserts", html)
        self.assertIn("4.9", html)
        self.assertIn("₹400", html)
        self.assertIn("From the catalog", html)
        self.assertIn("From the model", html)
        self.assertIn("Milano leads the short list.", html)
        self.assertNotIn("secret prompt", html)
        self.assertNotIn("9999", html.split("From the model")[0])

    def test_names_are_escaped(self) -> None:
        row = restaurant("r1", "<script>alert(1)</script>")

        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(preference=preference, rows=(row,), empty=False, groq_reply="{}")

        def rank_fn(shortlist: Shortlist) -> Recommendations:
            return Recommendations(
                items=(
                    Recommendation(
                        id=row.id,
                        name=row.name,
                        cuisine=row.cuisine,
                        rating=row.rating,
                        cost=row.cost,
                        explanation="Fits the filter.",
                    ),
                )
            )

        html = render_page(
            build_page(
                {
                    "location": "Indiranagar",
                    "budget": "800",
                    "cuisine": "Ice Cream",
                    "min_rating": "4",
                    "notes": "",
                },
                prepare_fn=prepare_fn,
                rank_fn=rank_fn,
            )
        )
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert", html)

    def test_unknown_location_is_rejected_before_retrieve(self) -> None:
        called: list[str] = []

        def prepare_fn(preference: Preference) -> Shortlist:
            called.append("prepare")
            return Shortlist(preference=preference, rows=(), empty=True)

        page = build_page(
            {
                "location": "Nowhere",
                "budget": "800",
                "cuisine": "Italian",
                "min_rating": "4",
                "notes": "",
            },
            locations=("Indiranagar", "Banashankari"),
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: called.append("rank"),
        )
        self.assertEqual(page.status, "errors")
        self.assertIn("location", page.errors)
        self.assertEqual(called, [])
        html = render_page(page)
        self.assertIn("Indiranagar", html)
        self.assertIn("location must be one of the catalog locations", html)
        self.assertNotIn('name="limit"', html)
        self.assertNotIn("relax_rating", html)

    def test_retrieve_failure_is_shown(self) -> None:
        def prepare_fn(preference: Preference) -> Shortlist:
            raise RetrieveError("Groq request failed with status 404")

        page = build_page(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "",
            },
            prepare_fn=prepare_fn,
            rank_fn=lambda shortlist: self.fail("rank should not run"),
        )
        self.assertEqual(page.status, "failed")
        self.assertIn("404", render_page(page))

    def test_model_failure_shows_catalog_cards_with_catalog_notes(self) -> None:
        row = restaurant("r1", "Milano Ice Cream")

        def prepare_fn(preference: Preference) -> Shortlist:
            return Shortlist(
                preference=preference,
                rows=(row,),
                empty=False,
                groq_reply=None,
                groq_error="Groq request failed",
            )

        page = build_page(
            {
                "location": "Indiranagar",
                "budget": "800",
                "cuisine": "Ice Cream",
                "min_rating": "4",
                "notes": "",
            },
            prepare_fn=prepare_fn,
            rank_fn=rank,
        )
        self.assertEqual(page.status, "unranked")
        html = render_page(page)
        self.assertIn(UNRANKED_MESSAGE, html)
        self.assertIn("Milano Ice Cream", html)
        self.assertIn("Ice Cream, Desserts", html)
        self.assertIn("4.9", html)
        self.assertIn("₹400", html)
        self.assertIn("Catalog note", html)
        self.assertIn("catalog facts only", html)
        self.assertNotIn("From the model", html)


if __name__ == "__main__":
    unittest.main()
