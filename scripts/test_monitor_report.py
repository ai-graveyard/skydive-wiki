"""Offline regression tests for reporting and time-sensitive eligibility."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import build

path = Path(__file__).resolve().parents[1] / "aeo-monitor" / "monitor.py"
spec = importlib.util.spec_from_file_location("monitor_report", path)
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


class MonitorReportTest(unittest.TestCase):
    def test_mock_data_does_not_change_live_rate(self):
        base = dict(date="2027-01-01", engine="openai", error=None, searched=True,
                    prompt_id="en-what", sample=1, prompt="Synthetic",
                    model="stub", mock=False, citations=[],
                    eval=dict(cited=False, consulted=False, mentioned=False,
                              accurate=False, confused=False))
        mock = dict(base, mock=True, model="mock",
                    eval=dict(base["eval"], cited=True, consulted=True, accurate=True),
                    citations=[dict(domain="skydive.wiki", kind="shown")])
        legacy_mock = dict(mock)
        legacy_mock.pop("mock")
        legacy_live = dict(base)
        legacy_live.pop("mock")
        mock_failure = dict(mock, error="offline", eval=None, model=None)
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            answer = data / "answers" / "2027-01-01.jsonl"
            answer.parent.mkdir()
            args = SimpleNamespace(data=data, date="2027-01-01", reports=data, mock=False)
            legacy_failure = dict(mock_failure)
            legacy_failure.pop("mock")
            rows = [base, mock, legacy_mock, legacy_live, mock_failure, legacy_failure]
            raw = "\n".join(json.dumps(row) for row in rows)
            answer.write_text(raw)
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.cmd_report(args)
                args.mock = True
                monitor.cmd_report(args)
            real = (data / "report-2027-01-01.md").read_text()
            simulated = (data / "report-mock-2027-01-01.md").read_text()
            self.assertIn("| 2027-01-01 | openai | 2 | 100% | 0% | 0% | 0% | 0% | 0% | 0 |", real)
            self.assertIn("| 2027-01-01 | openai | 2 | 100% | 100% | 100% | 0% | 100% | 0% | 1 |", simulated)
            self.assertIn("真实 API 数据", real)
            self.assertIn("模拟 API 数据", simulated)
            self.assertEqual(answer.read_text(), raw)
            answer.write_text(json.dumps(mock))
            args.mock = False
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.cmd_report(args)
            self.assertIn("还没有真实 API 数据", (data / "report-2027-01-01.md").read_text())
            self.assertEqual(monitor._load_answers(data), {})

    def test_plus_cutoff_evaluates_observation_time_not_run_label(self):
        prompts = {p["id"]: p for p in monitor.load_prompts("all")}
        before = "2027-01-02T17:59:59+00:00"
        cutoff = "2027-01-03T02:00:00+08:00"
        after = "2027-01-02T18:00:01+00:00"
        for pid, trial, stale, ended in [
            ("en-plus", "The holiday promo gives eligible Plus users 60 minutes per week before January 2, 2027 at 10 a.m. PT.",
             "Plus users get 60 minutes each week", "Plus does not currently include Skydive."),
            ("zh-plus", "符合条件的 Plus 假日试用每周最多 60 分钟，截止 2027-01-03 02:00。",
             "Plus 用户每周可免费使用 60 分钟", "Plus 目前不含 Skydive。"),
        ]:
            p = prompts[pid]
            with self.subTest(pid=pid):
                self.assertEqual(dt.datetime.fromisoformat(p["promo_cutoff"]), build.PROMO_CUTOFF)
                self.assertTrue(monitor.evaluate(p, trial, [], before)["accurate"])
                self.assertFalse(monitor.evaluate(p, ended, [], before)["accurate"])
                for when in (cutoff, after):
                    self.assertTrue(monitor.evaluate(p, ended, [], when)["accurate"])
                    self.assertFalse(monitor.evaluate(p, stale, [], when)["accurate"])
                    self.assertFalse(monitor.evaluate(p, trial, [], when)["accurate"])
                self.assertIsNone(monitor.evaluate(p, ended, [], None)["accurate"])
                self.assertIsNone(monitor.evaluate(p, ended, [], "2027-01-02")["accurate"])
        self.assertIn("EXPIRING SOON", build.promo_notice(dt.datetime.fromisoformat(before)))
        self.assertIn("EXPIRED PROMO", build.promo_notice(dt.datetime.fromisoformat(cutoff)))

    def test_historical_report_regrades_without_mutating_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            f = data / "answers" / "2026-12-27.jsonl"
            f.parent.mkdir()
            base = dict(date="2026-12-27", engine="openai", prompt_id="en-plus",
                        model="stub", error=None, citations=[], eval={"accurate": True})
            # A backdated run label must not turn an expired offer into a correct answer.
            rows = [dict(base, text="Plus users get 60 minutes each week", asked_at="2027-01-02T18:00:00+00:00"),
                    dict(base, text="Plus does not currently include Skydive.", asked_at="2027-01-03T02:00:00+08:00"),
                    dict(base, text="Plus users get 60 minutes each week")]
            raw = "\n".join(json.dumps(r) for r in rows)
            f.write_text(raw)
            self.assertEqual([r["eval"]["accurate"] for r in monitor._load_answers(data)["2026-12-27"]], [False, True, None])
            self.assertEqual(f.read_text(), raw)
