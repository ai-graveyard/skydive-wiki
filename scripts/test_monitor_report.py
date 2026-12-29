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
    def test_invalid_mock_success_is_retried_and_does_not_warn_in_live_report(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            data = Path(tmp)
            args = SimpleNamespace(data=data, reports=data, date="2026-12-29", mock=False,
                                   engines="openai", prompts="en-what", samples=1,
                                   concurrency=1, resume=True)
            log = data / "answers" / f"{args.date}.jsonl"
            log.parent.mkdir()
            row = dict(date=args.date, engine="openai", prompt_id="en-what", prompt="Synthetic",
                       sample=1, mock=True, error=None, text="ok", searched=False, citations=[],
                       eval={"accurate": False})
            log.write_text(json.dumps(row), encoding="utf-8")
            monitor.cmd_report(args)
            self.assertEqual(err.getvalue(), "")
            self.assertNotIn("跳过了", (data / f"report-{args.date}.md").read_text(encoding="utf-8"))
            args.mock = True
            with patch.object(monitor, "_mock", wraps=monitor._mock) as ask:
                monitor.cmd_ask(args)
                monitor.cmd_ask(args)
                ask.assert_called_once()
            monitor.cmd_report(args)
            report = (data / f"report-mock-{args.date}.md").read_text(encoding="utf-8")
            self.assertIn("跳过了 1 条", report)
            self.assertIn(f"| {args.date} | openai | 1 |", report)

    def test_incomplete_json_objects_do_not_break_report_tables(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            data = Path(tmp)
            log = data / "answers" / "2026-12-29.jsonl"
            log.parent.mkdir()
            good = dict(date="2026-12-29", engine="openai", mock=True, error=None, text="ok",
                        prompt_id="en-what", prompt="Synthetic", searched=False, citations=[],
                        eval=monitor.evaluate({}, "ok", []))
            rows = [dict(good, eval={"accurate": False}), dict(good, citations=["private-marker"]), good]
            log.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            monitor.cmd_report(SimpleNamespace(data=data, reports=data, mock=True, date="2026-12-29"))
            report = (data / "report-mock-2026-12-29.md").read_text(encoding="utf-8")
            self.assertIn("跳过了 2 条", report)
            self.assertIn("| 2026-12-29 | openai | 1 |", report)
            self.assertNotIn("private-marker", err.getvalue() + report)

    def test_resume_and_report_preserve_physical_jsonl_lines(self):
        for tail in (b"", b'\n{"text":"private-marker', b'\n{"text":"private-marker\xe4\xb8'):
            with self.subTest(tail=tail), tempfile.TemporaryDirectory() as tmp, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                data = Path(tmp)
                args = SimpleNamespace(data=data, date="2026-12-27", reports=data, mock=True,
                                       engines="openai", prompts="en-what", samples=2,
                                       concurrency=1, resume=True)
                log = data / "answers" / f"{args.date}.jsonl"
                log.parent.mkdir()
                row = dict(date=args.date, engine="openai", prompt_id="en-what", sample=1,
                           prompt="Synthetic", mock=True, error=None, searched=False, citations=[],
                           text="mac\u2028screen\u2029desktop", eval=monitor.evaluate({}, "mac", []))
                raw = json.dumps(row, ensure_ascii=False).encode() + tail
                log.write_bytes(raw)
                response = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}]}
                with patch.object(monitor, "_mock", return_value=response) as ask:
                    monitor.cmd_ask(args)
                    monitor.cmd_ask(args)
                    ask.assert_called_once()
                self.assertTrue(log.read_bytes().startswith(raw + b"\n"))
                self.assertEqual([r["sample"] for r in monitor._load_answers(data, mock=True)[args.date]], [1, 2])
                monitor.cmd_report(args)
                report = (data / f"report-mock-{args.date}.md").read_text(encoding="utf-8")
                self.assertIn(f"| {args.date} | openai | 2 |", report)
                if tail:
                    self.assertIn(f"{log.name}:2", err.getvalue())
                    self.assertIn("跳过了 1 条", report)
                    self.assertNotIn("private-marker", err.getvalue() + report)
                else:
                    self.assertEqual(err.getvalue(), "")

    def test_blank_answers_are_failures_and_can_be_retried(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            data = Path(tmp)
            args = SimpleNamespace(data=data, date="2026-12-27", reports=data, mock=True,
                                   engines="openai,perplexity,gemini", prompts="en-what", samples=1,
                                   concurrency=3, resume=True)
            log = data / "answers" / f"{args.date}.jsonl"
            log.parent.mkdir()
            legacy = dict(date=args.date, engine="openai", prompt_id="en-what", sample=1,
                          model="mock", text=" \t\n", error=None, eval={"accurate": False})
            raw = json.dumps(legacy) + "\n"
            log.write_bytes(raw.encode())
            with patch.object(monitor, "_mock", return_value={}) as ask:
                monitor.cmd_ask(args)
                self.assertEqual(ask.call_count, 3)
            failures = monitor._load_answers(data, mock=True)[args.date]
            self.assertEqual(len(failures), 4)
            self.assertTrue(all(r["error"] == "Empty answer" and r["eval"] is None for r in failures))
            monitor.cmd_ask(args)
            before = log.read_bytes()
            self.assertTrue(before.startswith(raw.encode()))
            monitor.cmd_ask(args)
            monitor.cmd_report(args)
            self.assertEqual(log.read_bytes(), before)
            report = (data / f"report-mock-{args.date}.md").read_text(encoding="utf-8")
            for engine in args.engines.split(","):
                line = next(s for s in report.splitlines() if s.startswith(f"| {args.date} | {engine} |"))
                self.assertIn(f"| {engine} | 1 |", line)
                self.assertTrue(line.endswith(" | 2 |" if engine == "openai" else " | 1 |"))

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
            answer.write_text(raw, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.cmd_report(args)
                args.mock = True
                monitor.cmd_report(args)
            real = (data / "report-2027-01-01.md").read_text(encoding="utf-8")
            simulated = (data / "report-mock-2027-01-01.md").read_text(encoding="utf-8")
            self.assertIn("| 2027-01-01 | openai | 2 | 100% | 0% | 0% | 0% | 0% | 0% | 0 |", real)
            self.assertIn("| 2027-01-01 | openai | 2 | 100% | 100% | 100% | 0% | 100% | 0% | 1 |", simulated)
            self.assertIn("真实 API 数据", real)
            self.assertIn("模拟 API 数据", simulated)
            self.assertEqual(answer.read_text(encoding="utf-8"), raw)
            answer.write_text(json.dumps(mock), encoding="utf-8")
            args.mock = False
            with contextlib.redirect_stdout(io.StringIO()):
                monitor.cmd_report(args)
            self.assertIn("还没有真实 API 数据", (data / "report-2027-01-01.md").read_text(encoding="utf-8"))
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
            f.write_text(raw, encoding="utf-8")
            self.assertEqual([r["eval"]["accurate"] for r in monitor._load_answers(data)["2026-12-27"]], [False, True, None])
            self.assertEqual(f.read_text(encoding="utf-8"), raw)
