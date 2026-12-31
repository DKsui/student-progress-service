import io
import json
import os
import subprocess
import sys
import threading
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from wsgiref.simple_server import WSGIRequestHandler, make_server

from student_progress.loader import load_data
from student_progress.log_analysis import analyze_log
from student_progress.request_logging import (
    close_request_logger,
    create_request_logger,
    log_request,
)
from student_progress.server import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
TEST_TOKEN = "test-only-secret-" + "a" * 32


def sample_event(status=200, duration=1.0, path="/report", error=None):
    return {
        "timestamp": "2026-12-31T10:00:00+00:00",
        "method": "GET",
        "path": path,
        "status": status,
        "duration_ms": duration,
        "error": error,
    }


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


class RequestLoggingTests(unittest.TestCase):
    def test_append_mode_and_multiline_errors_stay_valid_jsonl(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "журналы" / "запросы.jsonl"
            events = [sample_event(), sample_event(500, error="Ошибка\nподробности")]
            for event in events:
                logger = create_request_logger(path)
                try:
                    log_request(logger, event)
                finally:
                    close_request_logger(logger)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual([json.loads(line) for line in lines], events)

    def test_real_http_requests_produce_one_record_each_and_correct_statistics(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "requests.jsonl"
            logger = create_request_logger(path)
            data = load_data(DATA_DIR)
            client = build_opener(ProxyHandler({}))
            diagnostics = io.StringIO()
            try:
                with make_server(
                    "127.0.0.1", 0, create_app(data, logger, {"u-900": TEST_TOKEN}),
                    handler_class=QuietRequestHandler,
                ) as server:
                    thread = threading.Thread(
                        target=server.serve_forever,
                        kwargs={"poll_interval": 0.01},
                        daemon=True,
                    )
                    thread.start()
                    base_url = f"http://127.0.0.1:{server.server_port}"

                    def request(route, method="GET", token=TEST_TOKEN):
                        query = Request(
                            base_url + route,
                            method=method,
                            headers={"Authorization": f"Bearer {token}"},
                        )
                        try:
                            response = client.open(query, timeout=3)
                        except HTTPError as error:
                            response = error
                        with response:
                            response.read()
                            return response.status

                    try:
                        with redirect_stderr(diagnostics):
                            observed = [
                                request("/health"),
                                request("/report?user_id=u-101&class_id=c-10"),
                                request("/report"),
                                request("/missing"),
                                request("/report", "POST"),
                                request("/report?user_id=u-101&class_id=c-10", token="unknown"),
                                request("/report?user_id=u-103&class_id=c-11"),
                            ]
                            data["task_results_by_attempt"]["at-001"][0]["is_correct"] = "2"
                            observed.append(
                                request("/report?user_id=u-101&class_id=c-10")
                            )
                    finally:
                        server.shutdown()
                        thread.join(timeout=3)
            finally:
                close_request_logger(logger)

            self.assertEqual(observed, [200, 200, 400, 404, 405, 401, 403, 500])
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("test-only-secret", text)
            events = [json.loads(line) for line in text.splitlines()]
            self.assertNotIn("unknown", text)
            self.assertEqual(len(events), 8)
            self.assertEqual([event["status"] for event in events], observed)
            for event in events:
                self.assertEqual(
                    set(event),
                    {"timestamp", "method", "path", "status", "duration_ms", "error"},
                )
                self.assertGreaterEqual(event["duration_ms"], 0)
                self.assertEqual(
                    datetime.fromisoformat(event["timestamp"]).utcoffset(), timedelta(0)
                )
                self.assertNotIn("?", event["path"])
            self.assertIsNone(events[0]["error"])
            self.assertTrue(all(isinstance(event["error"], str) for event in events[2:]))
            self.assertIn("Некорректный is_correct", events[-1]["error"])
            summary = analyze_log(path)
            self.assertEqual(summary["requests_total"], 8)
            self.assertEqual(
                summary["status_counts"],
                {"200": 2, "400": 1, "404": 1, "405": 1, "401": 1, "403": 1, "500": 1},
            )
            self.assertEqual(summary["client_errors"], 5)
            self.assertEqual(summary["server_errors"], 1)
            self.assertEqual(
                summary["path_counts"], {"/health": 1, "/missing": 1, "/report": 6}
            )
            self.assertEqual(
                summary["average_duration_ms"],
                round(sum(event["duration_ms"] for event in events) / 8, 3),
            )


class LogAnalysisTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "requests.jsonl"

    def write_events(self, events):
        self.path.write_text(
            "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events),
            encoding="utf-8",
        )

    def test_known_statistics(self):
        self.write_events([
            sample_event(200, 1.0, "/health"),
            sample_event(400, 2.0, error="Ошибка запроса"),
            sample_event(500, 3.0, error="Ошибка данных"),
        ])
        self.assertEqual(
            analyze_log(self.path),
            {
                "requests_total": 3,
                "status_counts": {"200": 1, "400": 1, "500": 1},
                "client_errors": 1,
                "server_errors": 1,
                "average_duration_ms": 2.0,
                "path_counts": {"/health": 1, "/report": 2},
            },
        )

    def test_error_category_boundaries(self):
        self.write_events([sample_event(status) for status in (200, 399, 400, 499, 500, 599)])
        summary = analyze_log(self.path)
        self.assertEqual(summary["requests_total"], 6)
        self.assertEqual(summary["client_errors"], 2)
        self.assertEqual(summary["server_errors"], 2)

    def test_empty_log_has_unknown_average(self):
        self.path.write_text("", encoding="utf-8")
        self.assertEqual(
            analyze_log(self.path),
            {
                "requests_total": 0,
                "status_counts": {},
                "client_errors": 0,
                "server_errors": 0,
                "average_duration_ms": None,
                "path_counts": {},
            },
        )

    def test_blank_lines_are_ignored(self):
        self.path.write_text("\n" + json.dumps(sample_event()) + "\n  \n", encoding="utf-8")
        self.assertEqual(analyze_log(self.path)["requests_total"], 1)

    def test_invalid_records_report_the_physical_line_number(self):
        invalid_records = [
            "not json",
            json.dumps([]),
            json.dumps({"status": 200}),
        ]
        for field, value in [
            ("timestamp", None),
            ("timestamp", "2026-12-31T10:00:00"),
            ("method", ""),
            ("path", "report"),
            ("status", "200"),
            ("status", True),
            ("status", 600),
            ("duration_ms", -1),
            ("duration_ms", True),
            ("duration_ms", "1.0"),
            ("duration_ms", float("nan")),
            ("duration_ms", float("inf")),
            ("duration_ms", 10 ** 1000),
            ("error", []),
        ]:
            event = sample_event()
            event[field] = value
            invalid_records.append(json.dumps(event))
        for invalid in invalid_records:
            with self.subTest(invalid=invalid):
                self.path.write_text(
                    json.dumps(sample_event()) + "\n" + invalid + "\n", encoding="utf-8"
                )
                with self.assertRaisesRegex(ValueError, ":2:"):
                    analyze_log(self.path)


class LogAnalysisCommandTests(unittest.TestCase):
    def run_analysis(self, *args):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        return subprocess.run(
            [sys.executable, "-B", "-m", "student_progress.log_analysis", *args],
            cwd=PROJECT_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def test_command_outputs_json(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "requests.jsonl"
            path.write_text(json.dumps(sample_event(200, 2.5)) + "\n", encoding="utf-8")
            result = self.run_analysis(str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        summary = json.loads(result.stdout)
        self.assertEqual(summary["requests_total"], 1)
        self.assertEqual(summary["average_duration_ms"], 2.5)

    def test_invalid_json_and_missing_file_are_readable_errors(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "requests.jsonl"
            missing = Path(folder) / "missing.jsonl"
            path.write_text("broken json\n", encoding="utf-8")
            for source in (path, missing):
                with self.subTest(source=source):
                    result = self.run_analysis(str(source))
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("Ошибка анализа журнала:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_help_and_missing_argument(self):
        help_result = self.run_analysis("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("log_file", help_result.stdout)
        missing_result = self.run_analysis()
        self.assertEqual(missing_result.returncode, 2)
        self.assertIn("log_file", missing_result.stderr)


if __name__ == "__main__":
    unittest.main()
