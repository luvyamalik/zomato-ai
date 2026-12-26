import json
import os
import threading
import unittest
from http.client import HTTPConnection

from app.guard import (
    DEFAULT_GLOBAL_RATE_LIMIT,
    DEFAULT_MAX_BODY_BYTES,
    DEFAULT_RATE_LIMIT,
    RATE_LIMIT_MESSAGE,
    RateLimiter,
    load_config,
    validate_recommend_body,
)
from app.main import AppHandler, AppServer


GUARD_ENV = (
    "RECOMMEND_RATE_LIMIT",
    "RECOMMEND_GLOBAL_RATE_LIMIT",
    "RECOMMEND_RATE_WINDOW",
    "RECOMMEND_MAX_BODY_BYTES",
    "FORM_MAX_BODY_BYTES",
    "REQUEST_TIMEOUT_SECONDS",
    "GROQ_TIMEOUT_SECONDS",
)


class GuardConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: os.environ.pop(name, None) for name in GUARD_ENV}

    def tearDown(self) -> None:
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_local_defaults_stay_demo_friendly(self) -> None:
        config = load_config()
        self.assertEqual(config.rate_limit, DEFAULT_RATE_LIMIT)
        self.assertEqual(config.global_rate_limit, DEFAULT_GLOBAL_RATE_LIMIT)
        self.assertEqual(config.max_body_bytes, DEFAULT_MAX_BODY_BYTES)
        self.assertGreaterEqual(config.rate_limit, 20)

    def test_environment_overrides_limits(self) -> None:
        os.environ["RECOMMEND_RATE_LIMIT"] = "4"
        os.environ["RECOMMEND_GLOBAL_RATE_LIMIT"] = "7"
        os.environ["RECOMMEND_MAX_BODY_BYTES"] = "1024"
        config = load_config()
        self.assertEqual(config.rate_limit, 4)
        self.assertEqual(config.global_rate_limit, 7)
        self.assertEqual(config.max_body_bytes, 1024)

    def test_unknown_fields_are_rejected(self) -> None:
        errors = validate_recommend_body({"location": "Indiranagar", "limit": 50})
        self.assertIn("form", errors)

    def test_long_notes_are_rejected(self) -> None:
        errors = validate_recommend_body({"location": "Indiranagar", "notes": "x" * 501})
        self.assertIn("notes", errors)

    def test_repeated_hits_stay_blocked_in_the_window(self) -> None:
        limiter = RateLimiter(limit=2, window=60)
        self.assertTrue(limiter.allow("client")[0])
        self.assertTrue(limiter.allow("client")[0])
        self.assertFalse(limiter.allow("client")[0])
        self.assertFalse(limiter.allow("client")[0])
        self.assertTrue(limiter.allow("other")[0])


class RecommendEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: os.environ.pop(name, None) for name in GUARD_ENV}
        os.environ["RECOMMEND_RATE_LIMIT"] = "3"
        os.environ["RECOMMEND_GLOBAL_RATE_LIMIT"] = "5"
        os.environ["RECOMMEND_RATE_WINDOW"] = "60"
        os.environ["RECOMMEND_MAX_BODY_BYTES"] = "256"
        self.server = AppServer(("127.0.0.1", 0), AppHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_valid_shape_with_unknown_location_is_a_field_error(self) -> None:
        status, payload, _headers = self._post({"location": "Nowhere", "cuisine": "Italian"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["status"], "errors")
        self.assertIn("location", payload["errors"])

    def test_wrong_content_type_is_rejected(self) -> None:
        status, payload, _headers = self._post(
            {"location": "Indiranagar"},
            content_type="text/plain",
        )
        self.assertEqual(status, 415)
        self.assertEqual(payload["status"], "failed")

    def test_oversized_body_is_rejected(self) -> None:
        status, payload, _headers = self._post({"location": "Indiranagar", "notes": "x" * 400})
        self.assertEqual(status, 413)
        self.assertEqual(payload["status"], "failed")

    def test_invalid_json_is_rejected(self) -> None:
        status, payload, _headers = self._post_raw(b"{", content_type="application/json")
        self.assertEqual(status, 400)
        self.assertEqual(payload["errors"]["form"], "The search request must be a JSON object.")

    def test_rate_limit_blocks_repeated_requests(self) -> None:
        body = {"location": "Nowhere"}
        for _ in range(3):
            status, _payload, _headers = self._post(body)
            self.assertEqual(status, 400)
        status, payload, headers = self._post(body)
        self.assertEqual(status, 429)
        self.assertEqual(payload["message"], RATE_LIMIT_MESSAGE)
        self.assertTrue(headers.get("Retry-After"))
        status, payload, _headers = self._post(body)
        self.assertEqual(status, 429)
        self.assertEqual(payload["status"], "failed")

    def test_global_limit_protects_quota_across_clients(self) -> None:
        os.environ["RECOMMEND_RATE_LIMIT"] = "10"
        os.environ["RECOMMEND_GLOBAL_RATE_LIMIT"] = "2"
        self.server.application.guard = self.server.application.guard.from_env()
        self.server.guard = self.server.application.guard
        body = {"location": "Nowhere"}
        self.assertEqual(self._post(body)[0], 400)
        self.assertEqual(self._post(body)[0], 400)
        status, payload, _headers = self._post(body)
        self.assertEqual(status, 429)
        self.assertEqual(payload["message"], RATE_LIMIT_MESSAGE)

    def _post(
        self,
        payload: dict,
        *,
        content_type: str = "application/json",
    ) -> tuple[int, dict, dict[str, str]]:
        return self._post_raw(json.dumps(payload).encode("utf-8"), content_type=content_type)

    def _post_raw(self, body: bytes, *, content_type: str) -> tuple[int, dict, dict[str, str]]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(
                "POST",
                "/api/recommend",
                body=body,
                headers={"Content-Type": content_type, "Content-Length": str(len(body))},
            )
            response = connection.getresponse()
            raw = response.read()
            headers = {key: value for key, value in response.getheaders()}
            return response.status, json.loads(raw.decode("utf-8")), headers
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
