import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from app import create_server


class WebApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_health_endpoint(self):
        with urlopen(f"{self.base_url}/api/health", timeout=2) as response:
            payload = json.load(response)
        self.assertEqual(payload["status"], "ok")

    def test_report_endpoint(self):
        with urlopen(f"{self.base_url}/api/report", timeout=2) as response:
            payload = json.load(response)
        self.assertEqual(payload["meta"]["case_id"], "PBP-2026-001")
        self.assertEqual(len(payload["claims"]), 7)

    def test_dashboard_is_served(self):
        with urlopen(f"{self.base_url}/", timeout=2) as response:
            page = response.read().decode("utf-8")
        self.assertIn("ProofBeforePromise", page)

    def test_path_traversal_is_not_served(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(f"{self.base_url}/%2e%2e/engine.py", timeout=2)
        # HTTPError owns the open response; close it to avoid a ResourceWarning.
        with error.exception:
            self.assertIn(error.exception.code, {403, 404})


if __name__ == "__main__":
    unittest.main()
