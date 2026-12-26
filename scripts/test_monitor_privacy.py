"""Offline checks for error messages saved by the AEO monitor."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "aeo-monitor" / "monitor.py"
spec = importlib.util.spec_from_file_location("monitor", path)
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


class MonitorPrivacyTest(unittest.TestCase):
    def check_failure(self, exception, expected):
        def ask(prompt, mock):
            return monitor.post_json("https://example.invalid/", {}, {}, retries=1)

        with tempfile.TemporaryDirectory() as data:
            args = SimpleNamespace(data=data, date="2026-12-01", prompts="all", engines="test",
                                   mock=True, resume=False, samples=1, concurrency=1)
            prompt = {"id": "test", "prompt": "test", "lang": "en"}
            output = io.StringIO()
            with patch.dict(monitor.ENGINES, {"test": (ask, None)}), \
                    patch.object(monitor, "load_prompts", return_value=[prompt]), \
                    patch.object(monitor.urllib.request, "urlopen", side_effect=exception), \
                    patch.object(monitor.time, "sleep"), contextlib.redirect_stdout(output):
                monitor.cmd_ask(args)
            log = (Path(data) / "answers" / f"{args.date}.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("private-marker", log + output.getvalue())
            self.assertEqual(json.loads(log)["error"], expected)

    def test_http_status_without_reason_or_body(self):
        response = io.BytesIO(b"private-marker-body")
        error = urllib.error.HTTPError("https://example.invalid/", 401, "private-marker-reason", {}, response)
        self.check_failure(error, "HTTP 401")
        self.assertTrue(response.closed)

    def test_network_error_without_details(self):
        self.check_failure(urllib.error.URLError("private-marker"), "URLError")

    def test_unexpected_error_without_details(self):
        self.check_failure(RuntimeError("private-marker"), "RuntimeError")
