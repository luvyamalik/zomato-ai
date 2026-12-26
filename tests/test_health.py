import json
import threading
import unittest
from http.client import HTTPConnection
from io import BytesIO

from app.http import Application
from app.main import AppHandler, AppServer
from app.wsgi import create_app


class HealthEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = AppServer(("127.0.0.1", 0), AppHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_health_reports_catalog_access(self) -> None:
        for path in ("/health", "/api/health"):
            status, payload = self._get(path)
            self.assertEqual(status, 200)
            self.assertEqual(payload["status"], "ok")
            self.assertTrue(payload["catalog"])
            self.assertEqual(payload["restaurants"], 9492)
            self.assertEqual(payload["locations"], 92)

    def test_locations_contract_is_unchanged(self) -> None:
        status, payload = self._get("/api/locations")
        self.assertEqual(status, 200)
        self.assertIn("locations", payload)
        self.assertGreater(len(payload["locations"]), 0)

    def _get(self, path: str) -> tuple[int, dict]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            connection.close()


class WsgiHealthTests(unittest.TestCase):
    def test_wsgi_health_and_locations_match_the_json_contract(self) -> None:
        app = create_app(Application())
        health_status, health = _wsgi_get(app, "/health")
        locations_status, locations = _wsgi_get(app, "/api/locations")
        self.assertEqual(health_status, "200 OK")
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["catalog"])
        self.assertEqual(locations_status, "200 OK")
        self.assertIn("Indiranagar", locations["locations"])


def _wsgi_get(app, path: str) -> tuple[str, dict]:
    captured: dict[str, str] = {}

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        captured["status"] = status

    body = b"".join(
        app(
            {
                "REQUEST_METHOD": "GET",
                "PATH_INFO": path,
                "REMOTE_ADDR": "127.0.0.1",
                "wsgi.input": BytesIO(b""),
            },
            start_response,
        )
    )
    return captured["status"], json.loads(body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
