import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from student_progress.auth import AuthenticationError, authenticate, create_tokens, load_tokens
from student_progress.loader import load_data
from student_progress.server import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
TEST_TOKEN = "test-only-teacher-token-" + "a" * 32


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "auth.json"
        self.data = load_data(DATA_DIR)

    def test_generated_tokens_belong_to_teachers_and_are_private(self):
        self.assertEqual(create_tokens(self.path, self.data), 2)
        tokens = load_tokens(self.path, self.data)
        self.assertEqual(set(tokens), {"u-900", "u-901"})
        self.assertEqual(len(set(tokens.values())), 2)
        self.assertTrue(all(len(token) >= 32 for token in tokens.values()))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode) & 0o077, 0)
        for teacher_id, token in tokens.items():
            self.assertEqual(authenticate(f"Bearer {token}", tokens), teacher_id)

    def test_existing_file_is_not_overwritten(self):
        self.path.write_text("existing content", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            create_tokens(self.path, self.data)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "existing content")

    def test_no_teachers_does_not_create_a_file(self):
        self.data["users_by_id"] = {"u-101": {"role": "student"}}
        with self.assertRaisesRegex(ValueError, "нет учителей"):
            create_tokens(self.path, self.data)
        self.assertFalse(self.path.exists())

    def test_invalid_configuration_is_rejected_without_printing_tokens(self):
        for value in [[], {}, None, {"u-101": TEST_TOKEN}, {"unknown": TEST_TOKEN},
                      {"u-900": "short"}, {"u-900": 123},
                      {"u-900": "т" * 43}, {"u-900": "x " * 32},
                      {"u-900": TEST_TOKEN, "u-901": TEST_TOKEN}]:
            with self.subTest(value_type=type(value).__name__):
                self.path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(ValueError) as caught:
                    load_tokens(self.path, self.data)
                self.assertNotIn(TEST_TOKEN, str(caught.exception))
        for raw in [b"not json", b"\xff"]:
            self.path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "JSON в UTF-8"):
                load_tokens(self.path, self.data)

    def test_header_validation_and_case_insensitive_scheme(self):
        tokens = {"u-900": TEST_TOKEN}
        self.assertEqual(authenticate(f"bearer {TEST_TOKEN}", tokens), "u-900")
        for header in ["", "Bearer", "Bearer wrong", "Bearer токен",
                       f"Basic {TEST_TOKEN}", f"Bearer {TEST_TOKEN} extra"]:
            with self.subTest(header_type=header.split()[:1]):
                with self.assertRaises(AuthenticationError) as caught:
                    authenticate(header, tokens)
                self.assertNotIn(TEST_TOKEN, str(caught.exception))

    def test_application_without_tokens_still_requires_authentication(self):
        app = create_app(self.data)
        response = {}

        def start_response(status, headers, exc_info=None):
            response["status"] = status

        body = b"".join(app({"REQUEST_METHOD": "GET", "PATH_INFO": "/report",
                             "QUERY_STRING": "user_id=u-101&class_id=c-10"}, start_response))
        self.assertTrue(response["status"].startswith("401 "))
        self.assertIn("error", json.loads(body))

    def run_command(self, *args, cwd=PROJECT_ROOT):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        return subprocess.run(
            [sys.executable, "-B", "-m", "student_progress.auth", *args],
            cwd=cwd, env=environment, capture_output=True, text=True,
            encoding="utf-8", timeout=10, check=False,
        )

    def test_command_creates_file_without_exposing_values_and_preserves_it(self):
        result = self.run_command("--output", str(self.path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        original = self.path.read_bytes()
        for token in load_tokens(self.path, self.data).values():
            self.assertNotIn(token, result.stdout + result.stderr)
        again = self.run_command("--output", str(self.path))
        self.assertEqual(again.returncode, 1)
        self.assertIn("уже существует", again.stderr)
        self.assertNotIn("Traceback", again.stderr)
        self.assertEqual(self.path.read_bytes(), original)

    def test_help_without_data_and_missing_data_error(self):
        result = self.run_command("--help", cwd=self.path.parent)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--output", result.stdout)
        missing = self.run_command("--data-dir", str(self.path.parent / "missing"))
        self.assertEqual(missing.returncode, 1)
        self.assertIn("Ошибка создания токенов:", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)


if __name__ == "__main__":
    unittest.main()
