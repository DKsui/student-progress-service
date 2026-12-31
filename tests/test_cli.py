import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


class CliTests(unittest.TestCase):
    def run_cli(self, *args, cwd=PROJECT_ROOT):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        return subprocess.run(
            [sys.executable, "-B", "-m", "student_progress.cli", *args],
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def test_anna_report_is_valid_json_with_readable_cyrillic(self):
        result = self.run_cli("u-101", "c-10")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("Анна Смирнова", result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["user"]["user_id"], "u-101")
        self.assertEqual(
            report["progress"],
            {
                "tests_completed": 2,
                "tests_total": 3,
                "accuracy_average_percent": 75.0,
            },
        )
        self.assertEqual(len(report["tests"]), 3)

    def test_boris_and_vera_receive_null_accuracy(self):
        for user_id, class_id, status in [
            ("u-102", "c-10", "in_progress"),
            ("u-103", "c-11", "not_started"),
        ]:
            with self.subTest(user_id=user_id):
                result = self.run_cli(user_id, class_id)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                report = json.loads(result.stdout)
                self.assertIsNone(report["progress"]["accuracy_average_percent"])
                self.assertEqual(report["tests"][0]["status"], status)

    def test_help_works_without_a_data_directory(self):
        with TemporaryDirectory() as folder:
            result = self.run_cli("--help", cwd=folder)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertIn("user_id", result.stdout)
        self.assertIn("class_id", result.stdout)
        self.assertIn("--data-dir", result.stdout)

    def test_missing_argument_has_exit_code_two(self):
        result = self.run_cli("u-101")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("class_id", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_queries_write_only_to_stderr(self):
        for user_id, class_id, message in [
            ("u-103", "c-10", "не входит в класс"),
            ("u-missing", "c-10", "Пользователь не найден"),
            ("u-101", "c-missing", "Класс не найден"),
            ("u-900", "c-10", "не является учеником"),
        ]:
            with self.subTest(user_id=user_id, class_id=class_id):
                result = self.run_cli(user_id, class_id)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_data_directory_is_a_readable_error(self):
        with TemporaryDirectory() as folder:
            missing = str(Path(folder) / "missing")
            result = self.run_cli("u-101", "c-10", "--data-dir", missing)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Ошибка:", result.stderr)
        self.assertIn("user.csv", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_custom_data_directory_with_spaces_from_another_working_directory(self):
        with TemporaryDirectory() as folder:
            copied = Path(folder) / "копия CSV"
            shutil.copytree(DATA_DIR, copied)
            users = copied / "user.csv"
            text = users.read_text(encoding="utf-8")
            users.write_text(text.replace("Анна", "Алина"), encoding="utf-8")
            result = self.run_cli(
                "u-101", "c-10", "--data-dir", str(copied), cwd=folder
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["user"]["full_name"], "Алина Смирнова")

    def test_missing_csv_field_is_reported_without_traceback(self):
        with TemporaryDirectory() as folder:
            copied = Path(folder) / "data"
            shutil.copytree(DATA_DIR, copied)
            users = copied / "user.csv"
            text = users.read_text(encoding="utf-8")
            users.write_text(text.replace("id,role", "key,role", 1), encoding="utf-8")
            result = self.run_cli("u-101", "c-10", "--data-dir", str(copied))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Ошибка данных: отсутствует поле 'id'", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_result_is_reported_without_traceback(self):
        with TemporaryDirectory() as folder:
            copied = Path(folder) / "data"
            shutil.copytree(DATA_DIR, copied)
            results = copied / "task_attempt.csv"
            text = results.read_text(encoding="utf-8")
            results.write_text(
                text.replace("ta-001,at-001,q-01,1", "ta-001,at-001,q-01,2"),
                encoding="utf-8",
            )
            result = self.run_cli("u-101", "c-10", "--data-dir", str(copied))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Некорректный is_correct", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
