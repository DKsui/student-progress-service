import argparse
import csv
import json
import sys
from pathlib import Path

from student_progress.loader import load_data
from student_progress.report import build_report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Отчёт об успеваемости ученика"
    )
    parser.add_argument("user_id")
    parser.add_argument("class_id")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
    )
    args = parser.parse_args()

    try:
        data = load_data(args.data_dir)
        report = build_report(data, args.user_id, args.class_id)
    except KeyError as error:
        print(
            f"Ошибка данных: отсутствует поле {error}",
            file=sys.stderr,
        )
        return 1
    except (OSError, ValueError, csv.Error) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
