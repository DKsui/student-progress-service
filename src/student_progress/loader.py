import csv
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)


def index_by_id(
    rows: list[dict[str, str]],
) -> dict[str, dict[str, str]]:
    index = {}

    for row in rows:
        row_id = row["id"]

        if row_id in index:
            raise ValueError(f"Повторяющийся id: {row_id}")

        index[row_id] = row

    return index


def group_by(
    rows: list[dict[str, str]],
    field: str,
) -> dict[str, list[dict[str, str]]]:
    groups = {}

    for row in rows:
        value = row[field]

        if value not in groups:
            groups[value] = []

        groups[value].append(row)

    return groups


def load_data(data_dir: Path) -> dict:
    table_names = (
        "user",
        "class",
        "class_user_link",
        "test",
        "task",
        "test_task_link",
        "test_class_user_link",
        "test_attempt",
        "task_attempt",
    )

    tables = {}

    for name in table_names:
        path = data_dir / f"{name}.csv"
        tables[name] = read_csv(path)

    return {
        "users_by_id": index_by_id(tables["user"]),
        "classes_by_id": index_by_id(tables["class"]),
        "tests_by_id": index_by_id(tables["test"]),
        "tasks_by_id": index_by_id(tables["task"]),
        "memberships_by_class": group_by(
            tables["class_user_link"], "class_id"
        ),
        "test_tasks_by_test": group_by(
            tables["test_task_link"], "test_id"
        ),
        "assignments_by_user": group_by(
            tables["test_class_user_link"], "user_id"
        ),
        "attempts_by_assignment": group_by(
            tables["test_attempt"], "assignment_id"
        ),
        "task_results_by_attempt": group_by(
            tables["task_attempt"], "test_attempt_id"
        ),
    }
