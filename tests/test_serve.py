import json
import os
import socket
import threading
import unittest
from http.client import HTTPConnection

from waitress.server import create_server

from app.serve import channel_timeout, server_threads
from app.wsgi import create_app


class ProductionServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {
            "SERVER_THREADS": os.environ.pop("SERVER_THREADS", None),
            "SERVER_CHANNEL_TIMEOUT": os.environ.pop("SERVER_CHANNEL_TIMEOUT", None),
        }
        self.port = _free_port()
        self.server = create_server(
            create_app(),
            host="127.0.0.1",
            port=self.port,
            threads=2,
            channel_timeout=10,
            ident="restaurant-catalog-test",
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.close()
        self.thread.join(timeout=5)
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_production_server_exposes_health_and_locations(self) -> None:
        health_status, health = self._get("/health")
        locations_status, locations = self._get("/api/locations")
        self.assertEqual(health_status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["catalog"])
        self.assertEqual(health["restaurants"], 9492)
        self.assertEqual(health["locations"], 92)
        self.assertEqual(locations_status, 200)
        self.assertGreater(len(locations["locations"]), 0)

    def test_production_defaults_are_configurable(self) -> None:
        self.assertEqual(server_threads(), 8)
        self.assertGreaterEqual(channel_timeout(), 40)
        os.environ["SERVER_THREADS"] = "3"
        os.environ["SERVER_CHANNEL_TIMEOUT"] = "25"
        self.assertEqual(server_threads(), 3)
        self.assertEqual(channel_timeout(), 25)

    def _get(self, path: str) -> tuple[int, dict]:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            connection.close()


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


if __name__ == "__main__":
    unittest.main()
