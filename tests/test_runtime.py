import os
import unittest

from app.main import DEFAULT_HOST, DEFAULT_PORT, bind_host, bind_port


class RuntimeConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_env = {
            "BACKEND_HOST": os.environ.pop("BACKEND_HOST", None),
            "BACKEND_PORT": os.environ.pop("BACKEND_PORT", None),
        }

    def tearDown(self) -> None:
        for name, value in self._saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_local_defaults(self) -> None:
        self.assertEqual(bind_host(), DEFAULT_HOST)
        self.assertEqual(bind_port(), DEFAULT_PORT)
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")
        self.assertEqual(DEFAULT_PORT, 8765)

    def test_environment_overrides_defaults(self) -> None:
        os.environ["BACKEND_HOST"] = "0.0.0.0"
        os.environ["BACKEND_PORT"] = "9000"
        self.assertEqual(bind_host(), "0.0.0.0")
        self.assertEqual(bind_port(), 9000)

    def test_cli_overrides_environment(self) -> None:
        os.environ["BACKEND_HOST"] = "0.0.0.0"
        os.environ["BACKEND_PORT"] = "9000"
        self.assertEqual(bind_host("127.0.0.1"), "127.0.0.1")
        self.assertEqual(bind_port(8765), 8765)

    def test_invalid_port_is_rejected(self) -> None:
        os.environ["BACKEND_PORT"] = "not-a-port"
        with self.assertRaises(ValueError):
            bind_port()
        os.environ["BACKEND_PORT"] = "70000"
        with self.assertRaises(ValueError):
            bind_port()


if __name__ == "__main__":
    unittest.main()
