import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path


def validate_log_record(record) -> None:
    """Проверить поля записи перед включением в статистику."""
    if not isinstance(record, dict):
        raise ValueError("Запись должна быть JSON-объектом")
    required = {"timestamp", "method", "path", "status", "duration_ms", "error"}
    missing = required - record.keys()
    if missing:
        raise ValueError("Не хватает полей: " + ", ".join(sorted(missing)))

    if not isinstance(record["timestamp"], str):
        raise ValueError("timestamp должен быть строкой ISO 8601")
    timestamp = datetime.fromisoformat(record["timestamp"])
    if timestamp.utcoffset() is None:
        raise ValueError("timestamp должен содержать часовой пояс")
    if not isinstance(record["method"], str) or not record["method"].strip():
        raise ValueError("method должен быть непустой строкой")
    if not isinstance(record["path"], str) or not record["path"].startswith("/"):
        raise ValueError("path должен быть строкой, начинающейся с /")
    if type(record["status"]) is not int or not 100 <= record["status"] <= 599:
        raise ValueError("status должен быть целым HTTP-кодом от 100 до 599")

    duration = record["duration_ms"]
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration < 0
    ):
        raise ValueError("duration_ms должен быть конечным неотрицательным числом")
    if record["error"] is not None and not isinstance(record["error"], str):
        raise ValueError("error должен быть строкой или null")


def analyze_log(path: Path) -> dict:
    """Прочитать JSONL построчно и посчитать статистику запросов."""
    status_counts = Counter()
    path_counts = Counter()
    requests_total = 0
    client_errors = 0
    server_errors = 0
    duration_total = 0.0

    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                validate_log_record(record)
            except (ValueError, OverflowError) as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error

            status = record["status"]
            requests_total += 1
            status_counts[str(status)] += 1
            path_counts[record["path"]] += 1
            duration_total += record["duration_ms"]
            if 400 <= status < 500:
                client_errors += 1
            elif 500 <= status < 600:
                server_errors += 1

    average_duration = None
    if requests_total:
        average_duration = round(duration_total / requests_total, 3)

    return {
        "requests_total": requests_total,
        "status_counts": dict(sorted(status_counts.items())),
        "client_errors": client_errors,
        "server_errors": server_errors,
        "average_duration_ms": average_duration,
        "path_counts": dict(sorted(path_counts.items())),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Анализ JSONL-журнала HTTP-запросов")
    parser.add_argument("log_file", type=Path)
    args = parser.parse_args()
    try:
        summary = analyze_log(args.log_file)
        print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        print(f"Ошибка анализа журнала: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
