"""Integration checks for a clean deploy: health, proxying, limits, and missing config."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from http.client import HTTPConnection
from pathlib import Path

from waitress.server import create_server

from app.guard import RATE_LIMIT_MESSAGE
from app.wsgi import create_app

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
ROUTES_MANIFEST = WEB / ".next" / "routes-manifest.json"


class BackendIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.port = _free_port()
        cls.server = create_server(
            create_app(),
            host="127.0.0.1",
            port=cls.port,
            threads=2,
            channel_timeout=20,
            ident="restaurant-catalog-integration",
        )
        import threading

        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        _wait_for(f"http://127.0.0.1:{cls.port}/health")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.close()
        cls.thread.join(timeout=5)

    def test_health_and_locations_are_available(self) -> None:
        health_status, health = _get_json(self.port, "/health")
        api_status, api_health = _get_json(self.port, "/api/health")
        locations_status, locations = _get_json(self.port, "/api/locations")
        self.assertEqual(health_status, 200)
        self.assertEqual(api_status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["catalog"])
        self.assertEqual(health["restaurants"], 9492)
        self.assertEqual(health["locations"], 92)
        self.assertEqual(api_health["restaurants"], health["restaurants"])
        self.assertEqual(locations_status, 200)
        self.assertIn("Indiranagar", locations["locations"])

    def test_recommend_works_without_a_groq_key(self) -> None:
        previous_key = os.environ.pop("GROQ_API_KEY", None)
        previous_env = os.environ.get("GROQ_ENV_FILE")
        missing = Path(tempfile.gettempdir()) / "zomato-missing-groq.env"
        if missing.exists():
            missing.unlink()
        os.environ["GROQ_ENV_FILE"] = str(missing)
        try:
            status, payload = _post_json(
                self.port,
                "/api/recommend",
                {
                    "location": "Indiranagar",
                    "cuisine": "Italian",
                    "budget": 1500,
                    "min_rating": 4,
                    "notes": "quiet",
                },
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
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "unranked")
        self.assertFalse(payload["ranked_by_model"])
        self.assertGreater(len(payload["items"]), 0)
        self.assertTrue(payload["items"][0]["name"])
        self.assertIn("catalog facts only", payload["items"][0]["explanation"])


class MissingCatalogHealthTests(unittest.TestCase):
    def test_health_is_unavailable_when_the_catalog_is_missing(self) -> None:
        previous = os.environ.get("CATALOG_DATA_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["CATALOG_DATA_DIR"] = tmp
            port = _free_port()
            server = create_server(
                create_app(),
                host="127.0.0.1",
                port=port,
                threads=1,
                channel_timeout=10,
                ident="restaurant-catalog-missing",
            )
            import threading

            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            try:
                status, payload = _get_json(port, "/health", expect_error=True)
                self.assertEqual(status, 503)
                self.assertEqual(payload["status"], "unavailable")
                self.assertFalse(payload["catalog"])
            finally:
                server.close()
                thread.join(timeout=5)
                if previous is None:
                    os.environ.pop("CATALOG_DATA_DIR", None)
                else:
                    os.environ["CATALOG_DATA_DIR"] = previous


class RateLimitIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {
            "RECOMMEND_RATE_LIMIT": os.environ.get("RECOMMEND_RATE_LIMIT"),
            "RECOMMEND_GLOBAL_RATE_LIMIT": os.environ.get("RECOMMEND_GLOBAL_RATE_LIMIT"),
        }
        os.environ["RECOMMEND_RATE_LIMIT"] = "2"
        os.environ["RECOMMEND_GLOBAL_RATE_LIMIT"] = "10"
        self.port = _free_port()
        self.server = create_server(
            create_app(),
            host="127.0.0.1",
            port=self.port,
            threads=2,
            channel_timeout=10,
            ident="restaurant-catalog-limit",
        )
        import threading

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

    def test_repeated_recommend_requests_are_rate_limited(self) -> None:
        body = {"location": "Nowhere"}
        self.assertEqual(_post_json(self.port, "/api/recommend", body)[0], 400)
        self.assertEqual(_post_json(self.port, "/api/recommend", body)[0], 400)
        status, payload, headers = _post_json(
            self.port, "/api/recommend", body, with_headers=True
        )
        self.assertEqual(status, 429)
        self.assertEqual(payload["message"], RATE_LIMIT_MESSAGE)
        self.assertTrue(headers.get("Retry-After"))


class FrontendBackendIntegrationTests(unittest.TestCase):
    frontend: subprocess.Popen[str] | None = None
    backend_server = None
    backend_thread = None
    frontend_port = 0
    started_backend = False

    @classmethod
    def setUpClass(cls) -> None:
        if not ROUTES_MANIFEST.is_file():
            raise unittest.SkipTest("frontend production build is missing")
        destination = _rewrite_destination()
        backend_port = _port_from_origin(destination)
        if not _healthy(destination.rstrip("/") + "/health"):
            cls.backend_server = create_server(
                create_app(),
                host="127.0.0.1",
                port=backend_port,
                threads=2,
                channel_timeout=20,
                ident="restaurant-catalog-frontend",
            )
            import threading

            cls.backend_thread = threading.Thread(target=cls.backend_server.run, daemon=True)
            cls.backend_thread.start()
            cls.started_backend = True
            _wait_for(f"http://127.0.0.1:{backend_port}/health")
        cls.frontend_port = _free_port()
        env = os.environ.copy()
        env["PORT"] = str(cls.frontend_port)
        env["HOSTNAME"] = "127.0.0.1"
        npm = "npm.cmd" if os.name == "nt" else "npm"
        cls.frontend = subprocess.Popen(
            [npm, "run", "start", "--", "-p", str(cls.frontend_port), "-H", "127.0.0.1"],
            cwd=WEB,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        _wait_for(f"http://127.0.0.1:{cls.frontend_port}/", timeout=40)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.frontend is not None:
            cls.frontend.terminate()
            try:
                cls.frontend.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.frontend.kill()
        if cls.started_backend and cls.backend_server is not None:
            cls.backend_server.close()
            if cls.backend_thread is not None:
                cls.backend_thread.join(timeout=5)

    def test_frontend_proxies_health_locations_and_recommend(self) -> None:
        health = _get_url_json(f"http://127.0.0.1:{self.frontend_port}/backend/health")
        locations = _get_url_json(f"http://127.0.0.1:{self.frontend_port}/backend/api/locations")
        recommend = _post_url_json(
            f"http://127.0.0.1:{self.frontend_port}/backend/api/recommend",
            {
                "location": "Indiranagar",
                "cuisine": "Italian",
                "budget": 1500,
                "min_rating": 0,
            },
        )
        home = urllib.request.urlopen(f"http://127.0.0.1:{self.frontend_port}/", timeout=10)
        self.assertEqual(home.status, 200)
        home.close()
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["catalog"])
        self.assertIn("Indiranagar", locations["locations"])
        self.assertIn(recommend["status"], {"ranked", "unranked", "empty"})
        self.assertIsInstance(recommend["items"], list)


def _rewrite_destination() -> str:
    payload = json.loads(ROUTES_MANIFEST.read_text(encoding="utf-8"))
    rewrites = payload.get("rewrites", {}).get("afterFiles") or []
    for item in rewrites:
        if item.get("source") == "/backend/:path*":
            destination = str(item.get("destination") or "")
            return destination.replace("/:path*", "")
    raise AssertionError("frontend rewrite for /backend is missing")


def _port_from_origin(origin: str) -> int:
    if origin.rsplit(":", 1)[-1].isdigit():
        return int(origin.rsplit(":", 1)[-1])
    return 80


def _healthy(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _wait_for(url: str, timeout: float = 20) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
        time.sleep(0.25)
    raise AssertionError(f"timed out waiting for {url}: {last_error}")


def _get_json(port: int, path: str, *, expect_error: bool = False) -> tuple[int, dict]:
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        if not expect_error:
            return response.status, payload
        return response.status, payload
    finally:
        connection.close()


def _post_json(
    port: int,
    path: str,
    payload: dict,
    *,
    with_headers: bool = False,
):
    body = json.dumps(payload).encode("utf-8")
    connection = HTTPConnection("127.0.0.1", port, timeout=40)
    try:
        connection.request(
            "POST",
            path,
            body=body,
            headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
        )
        response = connection.getresponse()
        parsed = json.loads(response.read().decode("utf-8"))
        headers = {key: value for key, value in response.getheaders()}
        if with_headers:
            return response.status, parsed, headers
        return response.status, parsed
    finally:
        connection.close()


def _get_url_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def _post_url_json(url: str, payload: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


if __name__ == "__main__":
    unittest.main()
