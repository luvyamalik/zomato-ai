import json
import os
import unittest

from app.streamlit_api import client_ip, dispatch, reset_application_for_tests
from app.streamlit_runtime import apply_secrets, prepare_runtime, reset_runtime_for_tests


class StreamlitRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: os.environ.get(name) for name in ("GROQ_API_KEY", "GROQ_MODEL")}
        os.environ.pop("GROQ_API_KEY", None)
        os.environ.pop("GROQ_MODEL", None)
        reset_runtime_for_tests()
        reset_application_for_tests()

    def tearDown(self) -> None:
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        reset_runtime_for_tests()
        reset_application_for_tests()

    def test_secrets_fill_empty_environment(self) -> None:
        apply_secrets({"GROQ_API_KEY": "from-secrets", "GROQ_MODEL": "secret-model"})
        self.assertEqual(os.environ["GROQ_API_KEY"], "from-secrets")
        self.assertEqual(os.environ["GROQ_MODEL"], "secret-model")

    def test_process_environment_wins_over_secrets(self) -> None:
        os.environ["GROQ_API_KEY"] = "from-process"
        apply_secrets({"GROQ_API_KEY": "from-secrets"})
        self.assertEqual(os.environ["GROQ_API_KEY"], "from-process")

    def test_blank_secret_does_not_set_environment(self) -> None:
        apply_secrets({"GROQ_API_KEY": "  "})
        self.assertFalse(os.environ.get("GROQ_API_KEY"))

    def test_prepare_runtime_reuses_the_local_catalog(self) -> None:
        report = prepare_runtime({})
        self.assertEqual(report["restaurants"], 9492)
        self.assertEqual(report["locations"], 92)

    def test_health_and_locations_routes(self) -> None:
        health = dispatch("GET", "/health", {}, b"", "127.0.0.1")
        locations = dispatch("GET", "/api/locations", {}, b"", "127.0.0.1")
        self.assertEqual(health.status, 200)
        self.assertEqual(json.loads(health.body)["status"], "ok")
        self.assertIn("Indiranagar", json.loads(locations.body)["locations"])

    def test_recommend_route_keeps_the_json_contract(self) -> None:
        previous_key = os.environ.pop("GROQ_API_KEY", None)
        previous_env = os.environ.get("GROQ_ENV_FILE")
        os.environ["GROQ_ENV_FILE"] = os.path.join(os.path.dirname(__file__), "missing-groq.env")
        try:
            body = json.dumps(
                {
                    "location": "Indiranagar",
                    "cuisine": "Italian",
                    "budget": 1500,
                    "min_rating": 4,
                }
            ).encode("utf-8")
            response = dispatch(
                "POST",
                "/api/recommend",
                {"Content-Type": "application/json"},
                body,
                "127.0.0.1",
            )
        finally:
            if previous_key is None:
                os.environ.pop("GROQ_API_KEY", None)
            else:
                os.environ["GROQ_API_KEY"] = previous_key
            if previous_env is None:
                os.environ.pop("GROQ_ENV_FILE", None)
            else:
                os.environ["GROQ_ENV_FILE"] = previous_env
        payload = json.loads(response.body)
        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "unranked")
        self.assertGreater(len(payload["items"]), 0)
        self.assertTrue(payload["items"][0]["name"])

    def test_forwarded_client_ip_uses_the_first_address(self) -> None:
        self.assertEqual(client_ip("10.0.0.1", "203.0.113.8, 10.0.0.1"), "203.0.113.8")
        self.assertEqual(client_ip("10.0.0.1", None), "10.0.0.1")
