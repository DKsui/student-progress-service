import unittest
from copy import deepcopy
from pathlib import Path

from student_progress.loader import load_data
from student_progress.report import build_report, select_attempt


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data = load_data(DATA_DIR)

    def test_anna_report(self):
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(
            report,
            {
                "user": {
                    "user_id": "u-101",
                    "full_name": "Анна Смирнова",
                    "class_id": "c-10",
                },
                "progress": {
                    "tests_completed": 2,
                    "tests_total": 3,
                    "accuracy_average_percent": 75.0,
                },
                "tests": [
                    {
                        "assignment_id": "a-001",
                        "test_id": "t-01",
                        "title": "Дроби",
                        "status": "completed",
                        "attempt_id": "at-001",
                        "tasks_total": 2,
                        "tasks_answered": 2,
                        "tasks_correct": 1,
                        "accuracy_percent": 50.0,
                    },
                    {
                        "assignment_id": "a-002",
                        "test_id": "t-02",
                        "title": "Уравнения",
                        "status": "completed",
                        "attempt_id": "at-002",
                        "tasks_total": 2,
                        "tasks_answered": 2,
                        "tasks_correct": 2,
                        "accuracy_percent": 100.0,
                    },
                    {
                        "assignment_id": "a-003",
                        "test_id": "t-03",
                        "title": "Геометрия",
                        "status": "not_started",
                        "attempt_id": None,
                        "tasks_total": 2,
                        "tasks_answered": 0,
                        "tasks_correct": 0,
                        "accuracy_percent": None,
                    },
                ],
            },
        )

    def test_boris_in_progress_is_not_a_completed_score(self):
        report = build_report(self.data, "u-102", "c-10")
        self.assertEqual(report["progress"]["tests_total"], 1)
        self.assertEqual(report["progress"]["tests_completed"], 0)
        self.assertIsNone(report["progress"]["accuracy_average_percent"])
        test = report["tests"][0]
        self.assertEqual(test["status"], "in_progress")
        self.assertEqual(test["tasks_answered"], 1)
        self.assertEqual(test["tasks_correct"], 1)
        self.assertIsNone(test["accuracy_percent"])

    def test_vera_has_an_assignment_without_an_attempt(self):
        report = build_report(self.data, "u-103", "c-11")
        self.assertEqual(report["progress"]["tests_total"], 1)
        self.assertEqual(report["progress"]["tests_completed"], 0)
        self.assertIsNone(report["progress"]["accuracy_average_percent"])
        self.assertEqual(report["tests"][0]["status"], "not_started")
        self.assertIsNone(report["tests"][0]["attempt_id"])

    def test_student_cannot_request_another_class(self):
        with self.assertRaisesRegex(ValueError, "не входит в класс"):
            build_report(self.data, "u-103", "c-10")

    def test_invalid_user_class_or_role(self):
        for user_id, class_id, message in [
            ("u-missing", "c-10", "Пользователь не найден"),
            ("u-101", "c-missing", "Класс не найден"),
            ("u-900", "c-10", "не является учеником"),
        ]:
            with self.subTest(user_id=user_id, class_id=class_id):
                with self.assertRaisesRegex(ValueError, message):
                    build_report(self.data, user_id, class_id)

    def test_student_without_assignments(self):
        self.data["assignments_by_user"].pop("u-101")
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(
            report["progress"],
            {
                "tests_completed": 0,
                "tests_total": 0,
                "accuracy_average_percent": None,
            },
        )
        self.assertEqual(report["tests"], [])

    def test_assignments_are_filtered_by_class(self):
        self.data["memberships_by_class"]["c-11"].append(
            {"class_id": "c-11", "user_id": "u-101"}
        )
        self.data["assignments_by_user"]["u-101"].append(
            {
                "id": "a-other-class",
                "test_id": "t-02",
                "class_id": "c-11",
                "user_id": "u-101",
                "assigned_at": "2026-12-31T09:00:00+03:00",
            }
        )
        first = build_report(self.data, "u-101", "c-10")
        second = build_report(self.data, "u-101", "c-11")
        self.assertEqual(first["progress"]["tests_total"], 3)
        self.assertEqual(second["progress"]["tests_total"], 1)
        self.assertEqual(second["tests"][0]["assignment_id"], "a-other-class")

    def test_zero_accuracy_is_different_from_unknown_accuracy(self):
        for attempt_id in ("at-001", "at-002"):
            for result in self.data["task_results_by_attempt"][attempt_id]:
                result["is_correct"] = "0"
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(report["progress"]["tests_completed"], 2)
        self.assertEqual(report["progress"]["accuracy_average_percent"], 0.0)

    def test_equal_test_weights_and_rounding_only_at_the_end(self):
        self.data["tasks_by_id"]["q-extra"] = {
            "id": "q-extra",
            "title": "Дополнительное задание",
        }
        self.data["test_tasks_by_test"]["t-02"].append(
            {"test_id": "t-02", "task_id": "q-extra", "order_number": "3"}
        )
        self.data["task_results_by_attempt"]["at-002"].append(
            {
                "id": "ta-extra",
                "test_attempt_id": "at-002",
                "task_id": "q-extra",
                "is_correct": "0",
            }
        )
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(report["tests"][1]["accuracy_percent"], 66.67)
        # (50 + 200/3) / 2 = 58.333..., а общий счёт 3/5 дал бы 60%.
        self.assertEqual(report["progress"]["accuracy_average_percent"], 58.33)

    def test_completed_attempt_requires_all_results(self):
        self.data["task_results_by_attempt"]["at-001"].pop()
        with self.assertRaisesRegex(ValueError, "нет результатов всех заданий"):
            build_report(self.data, "u-101", "c-10")

    def test_duplicate_task_result_is_rejected(self):
        duplicate = dict(self.data["task_results_by_attempt"]["at-001"][0])
        duplicate["id"] = "ta-duplicate"
        self.data["task_results_by_attempt"]["at-001"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "Повторный результат"):
            build_report(self.data, "u-101", "c-10")

    def test_task_result_must_belong_to_test(self):
        self.data["task_results_by_attempt"]["at-001"][0]["task_id"] = "q-06"
        with self.assertRaisesRegex(ValueError, "не входит в тест"):
            build_report(self.data, "u-101", "c-10")

    def test_invalid_correctness_value_is_rejected(self):
        self.data["task_results_by_attempt"]["at-001"][0]["is_correct"] = "2"
        with self.assertRaisesRegex(ValueError, "Некорректный is_correct"):
            build_report(self.data, "u-101", "c-10")

    def test_empty_test_is_rejected(self):
        self.data["test_tasks_by_test"]["t-01"] = []
        with self.assertRaisesRegex(ValueError, "нет заданий"):
            build_report(self.data, "u-101", "c-10")

    def test_unknown_test_is_rejected(self):
        self.data["assignments_by_user"]["u-101"][0]["test_id"] = "t-missing"
        with self.assertRaisesRegex(ValueError, "неизвестный тест"):
            build_report(self.data, "u-101", "c-10")

    def test_new_in_progress_attempt_keeps_completed_result(self):
        self.data["attempts_by_assignment"]["a-001"].append(
            {
                "id": "at-new",
                "assignment_id": "a-001",
                "status": "in_progress",
                "started_at": "2026-12-31T11:00:00+03:00",
                "finished_at": "",
            }
        )
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(report["tests"][0]["attempt_id"], "at-001")
        self.assertEqual(report["progress"]["accuracy_average_percent"], 75.0)

    def test_latest_completed_result_replaces_earlier_score(self):
        self.data["attempts_by_assignment"]["a-001"].append(
            {
                "id": "at-new",
                "assignment_id": "a-001",
                "status": "completed",
                "started_at": "2026-12-31T11:00:00+03:00",
                "finished_at": "2026-12-31T11:05:00+03:00",
            }
        )
        self.data["task_results_by_attempt"]["at-new"] = [
            {
                "id": f"ta-new-{number}",
                "test_attempt_id": "at-new",
                "task_id": task_id,
                "is_correct": "0",
            }
            for number, task_id in enumerate(("q-01", "q-02"), 1)
        ]
        report = build_report(self.data, "u-101", "c-10")
        self.assertEqual(report["tests"][0]["attempt_id"], "at-new")
        self.assertEqual(report["tests"][0]["accuracy_percent"], 0.0)
        self.assertEqual(report["progress"]["accuracy_average_percent"], 50.0)

    def test_report_does_not_change_loaded_data(self):
        original = deepcopy(self.data)
        build_report(self.data, "u-101", "c-10")
        self.assertEqual(self.data, original)


class AttemptSelectionTests(unittest.TestCase):
    def test_no_attempts(self):
        self.assertIsNone(select_attempt([]))

    def test_latest_started_attempt(self):
        attempts = [
            {
                "id": "at-new",
                "status": "in_progress",
                "started_at": "2026-12-31T11:00:00+03:00",
                "finished_at": "",
            },
            {
                "id": "at-old",
                "status": "in_progress",
                "started_at": "2026-12-31T10:00:00+03:00",
                "finished_at": "",
            },
        ]
        self.assertEqual(select_attempt(attempts)["id"], "at-new")

    def test_completion_time_and_time_zones_determine_latest_attempt(self):
        attempts = [
            {
                "id": "at-old",
                "status": "completed",
                "started_at": "2026-12-31T09:00:00+03:00",
                "finished_at": "2026-12-31T10:00:00+03:00",
            },
            {
                "id": "at-new",
                "status": "completed",
                "started_at": "2026-12-31T05:00:00+00:00",
                "finished_at": "2026-12-31T08:00:00+00:00",
            },
        ]
        self.assertEqual(select_attempt(attempts)["id"], "at-new")
        self.assertEqual(select_attempt(list(reversed(attempts)))["id"], "at-new")

    def test_tied_times_are_resolved_by_id(self):
        first = {
            "id": "at-001",
            "status": "in_progress",
            "started_at": "2026-12-31T10:00:00+03:00",
            "finished_at": "",
        }
        second = dict(first, id="at-002")
        self.assertEqual(select_attempt([second, first])["id"], "at-002")

    def test_invalid_attempts_are_rejected(self):
        valid = {
            "id": "at-001",
            "status": "completed",
            "started_at": "2026-12-31T10:00:00+03:00",
            "finished_at": "2026-12-31T10:05:00+03:00",
        }
        for changes in [
            {"status": "unknown"},
            {"finished_at": ""},
            {"started_at": "2026-12-31T10:00:00"},
            {"finished_at": "2026-12-31T10:05:00"},
            {"finished_at": "2026-12-31T09:00:00+03:00"},
            {"status": "in_progress"},
        ]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    select_attempt([dict(valid, **changes)])
        with self.assertRaisesRegex(ValueError, "Повторяющийся id"):
            select_attempt([valid, dict(valid)])


if __name__ == "__main__":
    unittest.main()
