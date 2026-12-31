from datetime import datetime


class RequestError(ValueError):
    """Некорректный запрос ученика или класса."""


def select_attempt(
    attempts: list[dict[str, str]],
) -> dict[str, str] | None:
    """Выбрать последнюю завершённую попытку, иначе последнюю начатую."""
    if not attempts:
        return None

    completed = []
    seen_ids = set()

    for attempt in attempts:
        attempt_id = attempt["id"]
        if attempt_id in seen_ids:
            raise ValueError(f"Повторяющийся id попытки: {attempt_id}")
        seen_ids.add(attempt_id)

        status = attempt["status"]
        if status not in {"completed", "in_progress"}:
            raise ValueError(f"Неизвестный статус попытки {attempt_id}: {status}")

        started = datetime.fromisoformat(attempt["started_at"])
        if started.utcoffset() is None:
            raise ValueError(f"Не указан часовой пояс начала попытки: {attempt_id}")

        if status == "completed":
            if not attempt["finished_at"]:
                raise ValueError(f"Нет времени завершения попытки: {attempt_id}")
            finished = datetime.fromisoformat(attempt["finished_at"])
            if finished.utcoffset() is None:
                raise ValueError(
                    f"Не указан часовой пояс завершения попытки: {attempt_id}"
                )
            if finished < started:
                raise ValueError(f"Попытка завершена раньше начала: {attempt_id}")
            completed.append(attempt)
        elif attempt["finished_at"]:
            raise ValueError(f"У начатой попытки заполнено время завершения: {attempt_id}")

    if completed:
        return max(
            completed,
            key=lambda attempt: (
                datetime.fromisoformat(attempt["finished_at"]),
                attempt["id"],
            ),
        )

    return max(
        attempts,
        key=lambda attempt: (
            datetime.fromisoformat(attempt["started_at"]),
            attempt["id"],
        ),
    )


def build_test_report(data: dict, assignment: dict[str, str]) -> dict:
    """Собрать результат одного назначения теста."""
    assignment_id = assignment["id"]
    test_id = assignment["test_id"]
    test = data["tests_by_id"].get(test_id)
    if test is None:
        raise ValueError(f"У назначения {assignment_id} неизвестный тест: {test_id}")

    task_links = data["test_tasks_by_test"].get(test_id, [])
    if not task_links:
        raise ValueError(f"У теста нет заданий: {test_id}")

    task_ids = set()
    for link in task_links:
        task_id = link["task_id"]
        if task_id not in data["tasks_by_id"]:
            raise ValueError(f"У теста {test_id} неизвестное задание: {task_id}")
        if task_id in task_ids:
            raise ValueError(f"Задание {task_id} повторяется в тесте {test_id}")
        task_ids.add(task_id)

    report = {
        "assignment_id": assignment_id,
        "test_id": test_id,
        "title": test["title"],
        "status": "not_started",
        "attempt_id": None,
        "tasks_total": len(task_ids),
        "tasks_answered": 0,
        "tasks_correct": 0,
        "accuracy_percent": None,
    }

    attempts = data["attempts_by_assignment"].get(assignment_id, [])
    attempt = select_attempt(attempts)
    if attempt is None:
        return report

    results = data["task_results_by_attempt"].get(attempt["id"], [])
    answered_ids = set()
    correct = 0

    for result in results:
        task_id = result["task_id"]
        if task_id not in task_ids:
            raise ValueError(
                f"Задание {task_id} из попытки {attempt['id']} не входит в тест {test_id}"
            )
        if task_id in answered_ids:
            raise ValueError(
                f"Повторный результат задания {task_id} в попытке {attempt['id']}"
            )
        if result["is_correct"] not in {"0", "1"}:
            raise ValueError(f"Некорректный is_correct у результата: {result['id']}")
        answered_ids.add(task_id)
        correct += int(result["is_correct"])

    if attempt["status"] == "completed" and answered_ids != task_ids:
        raise ValueError(
            f"В завершённой попытке {attempt['id']} нет результатов всех заданий"
        )

    report["status"] = attempt["status"]
    report["attempt_id"] = attempt["id"]
    report["tasks_answered"] = len(answered_ids)
    report["tasks_correct"] = correct
    if attempt["status"] == "completed":
        report["accuracy_percent"] = round(correct / len(task_ids) * 100, 2)

    return report


def build_report(data: dict, user_id: str, class_id: str) -> dict:
    """Проверить запрос и собрать прогресс ученика в указанном классе."""
    user = data["users_by_id"].get(user_id)
    if user is None:
        raise RequestError(f"Пользователь не найден: {user_id}")
    if user["role"] != "student":
        raise RequestError(f"Пользователь {user_id} не является учеником")
    if class_id not in data["classes_by_id"]:
        raise RequestError(f"Класс не найден: {class_id}")

    memberships = data["memberships_by_class"].get(class_id, [])
    belongs_to_class = False
    for membership in memberships:
        if membership["user_id"] == user_id:
            belongs_to_class = True
            break
    if not belongs_to_class:
        raise RequestError(f"Ученик {user_id} не входит в класс {class_id}")

    assignments = data["assignments_by_user"].get(user_id, [])
    tests = []
    assignment_ids = set()
    for assignment in assignments:
        if assignment["class_id"] != class_id:
            continue
        if assignment["id"] in assignment_ids:
            raise ValueError(f"Повторяющийся id назначения: {assignment['id']}")
        assignment_ids.add(assignment["id"])
        tests.append(build_test_report(data, assignment))

    percentages = []
    for test in tests:
        if test["status"] == "completed":
            # Усредняем исходные доли, чтобы не накапливать округление.
            percentages.append(test["tasks_correct"] / test["tasks_total"] * 100)

    average = None
    if percentages:
        average = round(sum(percentages) / len(percentages), 2)

    return {
        "user": {
            "user_id": user_id,
            "full_name": f"{user['first_name']} {user['last_name']}",
            "class_id": class_id,
        },
        "progress": {
            "tests_completed": len(percentages),
            "tests_total": len(tests),
            "accuracy_average_percent": average,
        },
        "tests": tests,
    }
