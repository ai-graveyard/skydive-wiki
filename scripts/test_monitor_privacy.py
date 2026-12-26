"""Offline checks for AEO API requests and answer logs."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.response
from email.message import Message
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
                    patch.object(monitor.urllib.request.OpenerDirector, "open", side_effect=exception), \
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

    def test_authenticated_post_stops_at_redirect(self):
        url = "https://first.invalid/api"
        headers = {"Authorization": "offline", "X-Goog-Api-Key": "offline"}
        for code in (301, 302, 303, 307, 308):
            response_headers = Message()
            response_headers["Location"] = "https://other.invalid/"
            response = urllib.response.addinfourl(io.BytesIO(), response_headers, url, code)
            response.msg = "Redirect"
            with self.subTest(code=code), \
                    patch.object(monitor.urllib.request, "getproxies", return_value={}), \
                    patch.object(monitor.urllib.request.HTTPSHandler, "https_open",
                                 side_effect=[response]) as send:
                with self.assertRaisesRegex(monitor._APIError, f"^HTTP {code}$"):
                    monitor.post_json(url, {}, headers)
                send.assert_called_once()
                request = send.call_args.args[0]
                self.assertEqual(request.full_url, url)
                for key in headers:
                    self.assertTrue(request.has_header(key.capitalize()))

    def test_resume_keeps_mock_and_live_samples_separate(self):
        calls = []

        def ask(prompt, mock):
            calls.append(mock)
            return {"model": "mock" if mock else "stub", "text": "ok", "citations": []}

        prompt = {"id": "one", "prompt": "offline", "lang": "en"}
        with tempfile.TemporaryDirectory() as data, \
                patch.object(monitor.os, "environ", {"TEST_ONLY": "offline"}), \
                patch.dict(monitor.ENGINES, {"test": (ask, "TEST_ONLY")}), \
                patch.object(monitor, "load_prompts", return_value=[prompt]), \
                contextlib.redirect_stdout(io.StringIO()):
            args = SimpleNamespace(data=data, date="2026-12-01", prompts="all", engines="test",
                                   resume=True, samples=3, concurrency=1, pause=0)
            path = Path(data) / "answers" / f"{args.date}.jsonl"
            path.parent.mkdir()
            # Legacy successes cover opposite modes. Failed samples must be retried.
            legacy = "".join(json.dumps({"engine": "test", "prompt_id": "one", "sample": i,
                                         "model": model, "error": error}) + "\n"
                             for i, model, error in [(1, "mock", None), (2, "stub", None),
                                                     (3, None, "HTTP 503")])
            path.write_text(legacy, encoding="utf-8")
            for args.mock in (True, False, True, False):
                monitor.cmd_ask(args)
            self.assertEqual(calls, [True, True, False, False])
            log = path.read_text(encoding="utf-8")
            self.assertTrue(log.startswith(legacy))
            rows = [json.loads(line) for line in log[len(legacy):].splitlines()]
            self.assertEqual([(r["mock"], r["sample"]) for r in rows],
                             [(True, 2), (True, 3), (False, 1), (False, 3)])
