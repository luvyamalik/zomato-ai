import csv
import json
import os
import tempfile
import unittest
from pathlib import Path

from app.catalog import build
from app.preferences import Preference
from source.phase3.retrieve import (
    DEFAULT_MODEL,
    RetrieveError,
    build_prompt,
    prepare,
    read_api_key,
    read_model,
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


def row(**overrides: str) -> dict[str, str]:
    base = {column: "" for column in HEADER}
    base.update(
        {
            "online_order": "Yes",
            "book_table": "No",
            "rest_type": "Casual Dining",
            "listed_in(type)": "Delivery",
            "listed_in(city)": "Indiranagar",
        }
    )
    base.update(overrides)
    return base


def catalog_rows() -> list[dict[str, str]]:
    rows = [
        row(
            name="Pricey Italian",
            location="Indiranagar",
            address="HAL",
            cuisines="Italian, Pizza",
            **{"approx_cost(for two people)": "800", "rate": "4.8/5", "votes": "90"},
            dish_liked="Pizza",
        ),
        row(
            name="Also Italian",
            location="Indiranagar",
            address="100 Feet",
            cuisines="Italian",
            **{"approx_cost(for two people)": "800", "rate": "4.2/5", "votes": "40"},
        ),
        row(
            name="Cheap Chinese",
            location="Banashankari",
            address="Main",
            cuisines="Chinese",
            **{"approx_cost(for two people)": "800", "rate": "3.5/5", "votes": "10"},
        ),
    ]
    for index in range(14):
        rows.append(
            row(
                name=f"More Italian {index}",
                location="Indiranagar",
                address=f"Lane {index}",
                cuisines="Italian",
                **{
                    "approx_cost(for two people)": "800",
                    "rate": "3.9/5",
                    "votes": "5",
                },
            )
        )
    return rows


class RetrieveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_env = {
            "GROQ_API_KEY": os.environ.pop("GROQ_API_KEY", None),
            "GROQ_MODEL": os.environ.pop("GROQ_MODEL", None),
        }
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data = root / "data"
        source = root / "zomato.csv"
        write_csv(source, catalog_rows())
        build(data_dir=self.data, source=source)
        self.env = root / ".env"
        self.env.write_text("GROQ_API_KEY=test-key\n", encoding="utf-8")
        self.calls: list[tuple[str, str]] = []

    def tearDown(self) -> None:
        for name, value in self._saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self.tmp.cleanup()

    def complete(self, prompt: str, api_key: str) -> str:
        self.calls.append((prompt, api_key))
        return json.dumps({"ranking": [], "summary": "ok"})

    def test_empty_match_does_not_call_groq(self) -> None:
        result = prepare(
            Preference("Nowhere", 800, "Italian", 4, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertTrue(result.empty)
        self.assertEqual(result.rows, ())
        self.assertIsNone(result.prompt)
        self.assertIsNone(result.groq_reply)
        self.assertEqual(self.calls, [])

    def test_hit_sends_only_filtered_ids_and_reads_the_key(self) -> None:
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4, "family-friendly"),
            data_dir=self.data,
            env_path=self.env,
            limit=2,
            complete=self.complete,
        )
        self.assertFalse(result.empty)
        self.assertEqual(len(result.rows), 2)
        self.assertEqual([row.name for row in result.rows], ["Pricey Italian", "Also Italian"])
        self.assertEqual(self.calls[0][1], "test-key")
        prompt = result.prompt or ""
        self.assertIn(result.rows[0].id, prompt)
        self.assertIn(result.rows[1].id, prompt)
        self.assertNotIn("Cheap Chinese", prompt)
        self.assertIn("family-friendly", prompt)
        self.assertIn("Do not add restaurants", prompt)
        self.assertEqual(result.groq_reply, json.dumps({"ranking": [], "summary": "ok"}))

    def test_default_cap_is_fifteen(self) -> None:
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 0, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertEqual(len(result.rows), 15)
        self.assertFalse(result.rating_relaxed)
        self.assertIn("This list contains 15 restaurants", result.prompt or "")
        self.assertIn("Maximum cost: 800 rupees", result.prompt or "")
        ids = {row.id for row in result.rows}
        prompt = result.prompt or ""
        self.assertTrue(all(row_id in prompt for row_id in ids))

    def test_cost_above_the_ceiling_matches_nothing(self) -> None:
        result = prepare(
            Preference("Indiranagar", 100, "Italian", 0, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertTrue(result.empty)
        self.assertEqual(self.calls, [])

    def test_fewer_than_five_matches_include_a_lower_rating(self) -> None:
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4.5, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertGreaterEqual(len(result.rows), 5)
        self.assertEqual(result.rows[0].name, "Pricey Italian")
        self.assertEqual(result.rows[1].name, "Also Italian")
        self.assertTrue(result.rating_relaxed)
        self.assertLess(result.applied_min_rating or 0, 4.5)
        self.assertIn("Fewer than 5 restaurants matched rating 4.5", result.prompt or "")

    def test_missing_key_keeps_the_shortlist_without_a_reply(self) -> None:
        self.env.write_text("GROQ_API_KEY=\n", encoding="utf-8")
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertFalse(result.empty)
        self.assertGreaterEqual(len(result.rows), 1)
        self.assertIsNone(result.groq_reply)
        self.assertIn("GROQ_API_KEY", result.groq_error or "")
        self.assertEqual(self.calls, [])

    def test_groq_failure_keeps_the_shortlist(self) -> None:
        def fail(prompt: str, api_key: str) -> str:
            self.calls.append((prompt, api_key))
            raise RetrieveError("Groq request failed with status 429")

        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4, None),
            data_dir=self.data,
            env_path=self.env,
            complete=fail,
        )
        self.assertFalse(result.empty)
        self.assertEqual([row.name for row in result.rows[:2]], ["Pricey Italian", "Also Italian"])
        self.assertIsNone(result.groq_reply)
        self.assertIn("429", result.groq_error or "")
        self.assertEqual(len(self.calls), 1)

    def test_failure_logs_omit_the_api_key(self) -> None:
        def fail(prompt: str, api_key: str) -> str:
            raise RetrieveError("Groq request failed with status 429")

        with self.assertLogs("source.phase3.retrieve", level="WARNING") as captured:
            prepare(
                Preference("Indiranagar", 800, "Italian", 4, None),
                data_dir=self.data,
                env_path=self.env,
                complete=fail,
            )
        joined = "\n".join(captured.output)
        self.assertNotIn("test-key", joined)
        self.assertNotIn("GROQ_API_KEY=", joined)

    def test_read_api_key_uses_the_env_file(self) -> None:
        self.assertEqual(read_api_key(self.env), "test-key")

    def test_process_env_overrides_the_env_file(self) -> None:
        os.environ["GROQ_API_KEY"] = "process-key"
        os.environ["GROQ_MODEL"] = "process-model"
        self.env.write_text("GROQ_API_KEY=file-key\nGROQ_MODEL=file-model\n", encoding="utf-8")
        self.assertEqual(read_api_key(self.env), "process-key")
        self.assertEqual(read_model(self.env), "process-model")
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertEqual(self.calls[0][1], "process-key")
        self.assertFalse(result.empty)

    def test_missing_env_file_uses_process_env(self) -> None:
        missing = self.env.with_name("missing.env")
        os.environ["GROQ_API_KEY"] = "process-key"
        os.environ["GROQ_MODEL"] = "process-model"
        self.assertEqual(read_api_key(missing), "process-key")
        self.assertEqual(read_model(missing), "process-model")
        result = prepare(
            Preference("Indiranagar", 800, "Italian", 4, None),
            data_dir=self.data,
            env_path=missing,
            complete=self.complete,
        )
        self.assertEqual(self.calls[0][1], "process-key")
        self.assertIsNone(result.groq_error)

    def test_missing_key_without_env_file_or_process_env(self) -> None:
        missing = self.env.with_name("missing.env")
        with self.assertRaises(RetrieveError) as raised:
            read_api_key(missing)
        self.assertIn("GROQ_API_KEY", str(raised.exception))

    def test_blank_process_env_falls_back_to_the_env_file(self) -> None:
        os.environ["GROQ_API_KEY"] = "  "
        os.environ["GROQ_MODEL"] = ""
        self.env.write_text("GROQ_API_KEY=file-key\nGROQ_MODEL=file-model\n", encoding="utf-8")
        self.assertEqual(read_api_key(self.env), "file-key")
        self.assertEqual(read_model(self.env), "file-model")

    def test_model_falls_back_to_the_default(self) -> None:
        self.assertEqual(read_model(self.env), DEFAULT_MODEL)

    def test_prompt_lists_facts_for_each_row(self) -> None:
        result = prepare(
            Preference("Banashankari", 800, "Chinese", 3, None),
            data_dir=self.data,
            env_path=self.env,
            complete=self.complete,
        )
        self.assertEqual(len(result.rows), 1)
        prompt = build_prompt(result.preference, list(result.rows))
        self.assertIn("Cheap Chinese", prompt)
        self.assertIn("3.5", prompt)
        self.assertIn("800", prompt)


if __name__ == "__main__":
    unittest.main()
