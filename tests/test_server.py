import io
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from wsgiref.simple_server import WSGIRequestHandler, make_server

from student_progress.loader import load_data
from student_progress.report import RequestError
from student_progress.server import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
TOKENS = {"u-900": "test-only-teacher-900-" + "a" * 32,
          "u-901": "test-only-teacher-901-" + "b" * 32}


class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


class HttpApiTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data_dir = Path(temporary.name) / "data"
        shutil.copytree(DATA_DIR, self.data_dir)
        self.data = load_data(self.data_dir)
        self.server = make_server(
            "127.0.0.1",
            0,
            create_app(self.data, tokens=TOKENS),
            handler_class=QuietRequestHandler,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self.close_server)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.client = build_opener(ProxyHandler({}))

    def close_server(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()

    def request_json(self, path, method="GET", token=TOKENS["u-900"], scheme="Bearer"):
        headers = {} if token is None else {"Authorization": f"{scheme} {token}"}
        request = Request(self.base_url + path, method=method, headers=headers)
        try:
            response = self.client.open(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            self.assertEqual(
                response.headers["Content-Type"], "application/json; charset=utf-8"
            )
            self.assertEqual(response.headers["Content-Length"], str(len(raw)))
            return response.status, json.loads(raw), response.headers

    def test_health(self):
        status, body, headers = self.request_json("/health", token=None)
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})

    def test_reports_for_three_students(self):
        for user_id, class_id, total, completed, average in [
            ("u-101", "c-10", 3, 2, 75.0),
            ("u-102", "c-10", 1, 0, None),
            ("u-103", "c-11", 1, 0, None),
        ]:
            with self.subTest(user_id=user_id):
                status, body, headers = self.request_json(
                    f"/report?user_id={user_id}&class_id={class_id}",
                    token=TOKENS["u-901" if class_id == "c-11" else "u-900"],
                )
                self.assertEqual(status, 200)
                self.assertEqual(body["user"]["user_id"], user_id)
                self.assertEqual(
                    body["progress"],
                    {
                        "tests_completed": completed,
                        "tests_total": total,
                        "accuracy_average_percent": average,
                    },
                )
                self.assertEqual(len(body["tests"]), total)

    def test_missing_unknown_and_wrong_scheme_tokens_are_unauthorized(self):
        for token, scheme in [(None, "Bearer"), ("unknown", "Bearer"),
                              (TOKENS["u-900"], "Basic"), ("", "Bearer")]:
            with self.subTest(token_present=token is not None, scheme=scheme):
                status, body, headers = self.request_json(
                    "/report?user_id=u-101&class_id=c-10", token=token, scheme=scheme
                )
                self.assertEqual(status, 401)
                self.assertEqual(headers["WWW-Authenticate"], "Bearer")
                self.assertEqual(body, {"error": "Нужен корректный Bearer-токен учителя"})

    def test_teachers_cannot_access_each_others_classes(self):
        for teacher_id, user_id, class_id in [("u-900", "u-103", "c-11"),
                                             ("u-901", "u-101", "c-10")]:
            with self.subTest(teacher_id=teacher_id):
                status, body, headers = self.request_json(
                    f"/report?user_id={user_id}&class_id={class_id}",
                    token=TOKENS[teacher_id],
                )
                self.assertEqual(status, 403)
                self.assertEqual(body, {"error": "Нет доступа к этому классу"})

    def test_authentication_precedes_parameter_validation(self):
        status, body, headers = self.request_json("/report", token=None)
        self.assertEqual(status, 401)

    def test_missing_empty_duplicate_and_unknown_parameters(self):
        for query in [
            "",
            "user_id=u-101",
            "user_id=&class_id=c-10",
            "user_id=u-101&class_id=%20",
            "user_id=u-101&user_id=u-102&class_id=c-10",
            "user_id=u-101&class_id=c-10&extra=1",
            "user_id=u-101&class_id=c-10&broken",
            "user_id=%FF&class_id=c-10",
            "&".join("user_id=u-101" for _ in range(11)),
        ]:
            with self.subTest(query=query):
                status, body, headers = self.request_json("/report?" + query)
                self.assertEqual(status, 400)
                self.assertIn("error", body)

    def test_invalid_queries_are_bad_requests(self):
        for user_id, class_id, message in [
            ("u-103", "c-10", "не входит в класс"),
            ("u-missing", "c-10", "Пользователь не найден"),
            ("u-101", "c-missing", "Класс не найден"),
            ("u-900", "c-10", "не является учеником"),
        ]:
            with self.subTest(user_id=user_id, class_id=class_id):
                status, body, headers = self.request_json(
                    f"/report?user_id={user_id}&class_id={class_id}"
                )
                self.assertEqual(status, 400)
                self.assertIn(message, body["error"])

    def test_unknown_route(self):
        status, body, headers = self.request_json("/missing")
        self.assertEqual(status, 404)
        self.assertEqual(body, {"error": "Адрес не найден"})

    def test_unsupported_method(self):
        status, body, headers = self.request_json("/report", method="POST")
        self.assertEqual(status, 405)
        self.assertEqual(headers["Allow"], "GET")
        self.assertIn("error", body)

    def test_data_errors_are_generic_server_errors(self):
        self.data["task_results_by_attempt"]["at-001"][0]["is_correct"] = "2"
        diagnostics = io.StringIO()
        with redirect_stderr(diagnostics):
            status, body, headers = self.request_json(
                "/report?user_id=u-101&class_id=c-10"
            )
        self.assertEqual(status, 500)
        self.assertEqual(body, {"error": "Внутренняя ошибка сервера"})
        self.assertIn("Некорректный is_correct", diagnostics.getvalue())
        status, body, headers = self.request_json("/health")
        self.assertEqual(status, 200)

    def test_requests_keep_loaded_data_after_csv_changes(self):
        users = self.data_dir / "user.csv"
        text = users.read_text(encoding="utf-8")
        users.write_text(text.replace("Анна", "Алина"), encoding="utf-8")
        status, body, headers = self.request_json(
            "/report?user_id=u-101&class_id=c-10"
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["user"]["full_name"], "Анна Смирнова")
        self.assertEqual(
            load_data(self.data_dir)["users_by_id"]["u-101"]["first_name"], "Алина"
        )

    def test_request_error_remains_a_value_error(self):
        self.assertIsInstance(RequestError("Некорректный запрос"), ValueError)


class ServerCommandTests(unittest.TestCase):
    def run_server(self, *args, cwd=PROJECT_ROOT):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        return subprocess.run(
            [sys.executable, "-B", "-m", "student_progress.server", *args],
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def test_help_without_data(self):
        with TemporaryDirectory() as folder:
            result = self.run_server("--help", cwd=folder)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        for option in ("--host", "--port", "--data-dir", "--log-file", "--auth-file"):
            self.assertIn(option, result.stdout)

    def test_invalid_port(self):
        for port in ("-1", "65536"):
            with self.subTest(port=port):
                result = self.run_server("--port", port)
                self.assertEqual(result.returncode, 2)
                self.assertIn("--port", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_data_directory(self):
        with TemporaryDirectory() as folder:
            result = self.run_server("--data-dir", str(Path(folder) / "missing"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Ошибка запуска сервера:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_missing_or_invalid_auth_configuration_stops_startup(self):
        with TemporaryDirectory() as folder:
            auth_file = Path(folder) / "auth.json"
            log_file = Path(folder) / "requests.jsonl"
            for content in [None, "not json", json.dumps({"u-101": "x" * 43})]:
                with self.subTest(content=content):
                    if content is not None:
                        auth_file.write_text(content, encoding="utf-8")
                    result = self.run_server(
                        "--auth-file", str(auth_file), "--log-file", str(log_file)
                    )
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("Ошибка запуска сервера:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertFalse(log_file.exists())

    def test_server_command_answers_requests_and_stops_on_interrupt(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        log_file = Path(temporary.name) / "requests.jsonl"
        auth_file = Path(temporary.name) / "auth.json"
        auth_file.write_text(json.dumps(TOKENS), encoding="utf-8")
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        process = subprocess.Popen(
            [
                sys.executable, "-B", "-m", "student_progress.server",
                "--port", "0", "--log-file", str(log_file),
                "--auth-file", str(auth_file),
            ],
            cwd=PROJECT_ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            start_new_session=True,
        )

        def cleanup_process():
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=5)
            else:
                process.stdout.close()
                process.stderr.close()

        self.addCleanup(cleanup_process)
        ready = queue.Queue()
        reader = threading.Thread(
            target=lambda: ready.put(process.stdout.readline()), daemon=True
        )
        reader.start()
        try:
            line = ready.get(timeout=5)
        except queue.Empty:
            self.fail("Сервер не сообщил адрес запуска за 5 секунд")
        reader.join(timeout=1)
        self.assertTrue(line.startswith("Сервер: http://127.0.0.1:"), line)
        base_url = line.removeprefix("Сервер: ").strip()
        client = build_opener(ProxyHandler({}))
        with client.open(base_url + "/health", timeout=3) as response:
            self.assertEqual(json.loads(response.read()), {"status": "ok"})
        query = Request(
            base_url + "/report?user_id=u-101&class_id=c-10",
            headers={"Authorization": f"Bearer {TOKENS['u-900']}"},
        )
        with client.open(query, timeout=3) as response:
            report = json.loads(response.read())
            self.assertEqual(report["progress"]["accuracy_average_percent"], 75.0)
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=5)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertIn("Сервер остановлен", stdout)
        self.assertNotIn("Traceback", stderr)
        events = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([event["path"] for event in events], ["/health", "/report"])
        self.assertEqual([event["status"] for event in events], [200, 200])


if __name__ == "__main__":
    unittest.main()
