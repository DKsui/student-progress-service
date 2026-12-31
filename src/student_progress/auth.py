import argparse
import csv
import json
import os
import re
import secrets
import sys
from pathlib import Path

from student_progress.loader import load_data
from student_progress.report import RequestError


class AuthenticationError(ValueError):
    """Токен не позволяет определить учителя."""


class AuthorizationError(ValueError):
    """Учитель определён, но доступа к классу нет."""


def load_tokens(path: Path, data: dict) -> dict[str, str]:
    """Прочитать и проверить локальную конфигурацию токенов."""
    try:
        tokens = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError) as error:
        raise ValueError("Файл токенов должен содержать корректный JSON в UTF-8") from error
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("Файл токенов должен содержать непустой объект JSON")

    seen = set()
    for teacher_id, token in tokens.items():
        user = data["users_by_id"].get(teacher_id)
        if user is None or user["role"] != "teacher":
            raise ValueError("В файле токенов указан неизвестный учитель")
        if not isinstance(token, str) or re.fullmatch(r"[A-Za-z0-9_-]{32,}", token) is None:
            raise ValueError("Токен должен содержать не менее 32 символов A-Z, a-z, 0-9, _ или -")
        if token in seen:
            raise ValueError("У каждого учителя должен быть собственный токен")
        seen.add(token)
    return tokens


def create_tokens(path: Path, data: dict) -> int:
    """Создать файл токенов с доступом владельцу, не заменяя существующий."""
    tokens = {
        user_id: secrets.token_urlsafe(32)
        for user_id, user in data["users_by_id"].items()
        if user["role"] == "teacher"
    }
    if not tokens:
        raise ValueError("В данных нет учителей для создания токенов")

    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(tokens, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return len(tokens)


def authenticate(header: str, tokens: dict[str, str]) -> str:
    """Вернуть ID учителя по Authorization: Bearer <token>."""
    parts = header.split()
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].isascii():
        for teacher_id, expected in tokens.items():
            if secrets.compare_digest(parts[1], expected):
                return teacher_id
    raise AuthenticationError("Нужен корректный Bearer-токен учителя")


def authorize_class(data: dict, teacher_id: str, class_id: str) -> None:
    """Проверить, что запрошенный класс принадлежит учителю."""
    classroom = data["classes_by_id"].get(class_id)
    if classroom is None:
        raise RequestError("Класс не найден")
    if classroom["teacher_id"] != teacher_id:
        raise AuthorizationError("Нет доступа к этому классу")


def main() -> int:
    parser = argparse.ArgumentParser(description="Создать локальные токены учителей")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("auth.local.json"))
    args = parser.parse_args()
    try:
        data = load_data(args.data_dir)
        count = create_tokens(args.output, data)
    except FileExistsError:
        print("Ошибка: файл токенов уже существует; он сохранён без изменений", file=sys.stderr)
        return 1
    except KeyError as error:
        print(f"Ошибка данных: отсутствует поле {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, csv.Error) as error:
        print(f"Ошибка создания токенов: {error}", file=sys.stderr)
        return 1
    print(f"Создан файл {args.output}. Учителей: {count}. Значения токенов не выводятся.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
