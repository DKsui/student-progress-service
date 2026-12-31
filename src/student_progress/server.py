import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from student_progress.auth import (
    AuthenticationError,
    AuthorizationError,
    authenticate,
    authorize_class,
    load_tokens,
)
from student_progress.loader import load_data
from student_progress.report import RequestError, build_report
from student_progress.request_logging import (
    close_request_logger,
    create_request_logger,
    log_request,
)


def json_response(start_response, status: HTTPStatus, payload: dict, headers=None):
    """Сформировать JSON-тело и заголовки HTTP-ответа."""
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    response_headers = [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))),
    ]
    if headers:
        response_headers.extend(headers)
    start_response(f"{status.value} {status.phrase}", response_headers)
    return [body]


def parse_report_params(query: str) -> tuple[str, str]:
    """Получить по одному непустому user_id и class_id из строки запроса."""
    try:
        params = parse_qs(
            query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=10,
        )
    except ValueError as error:
        raise RequestError("Некорректная строка параметров запроса") from error

    required = ("user_id", "class_id")
    if set(params) != set(required):
        raise RequestError("Нужны только параметры user_id и class_id")
    for name in required:
        if len(params[name]) != 1 or not params[name][0].strip():
            raise RequestError(f"Параметр {name} должен иметь одно непустое значение")

    return params["user_id"][0], params["class_id"][0]


def create_app(data: dict, logger=None, tokens=None):
    """Создать WSGI-приложение с уже загруженными данными."""
    tokens = dict(tokens or {})

    def handle_request(environ, start_response, context):
        if environ["REQUEST_METHOD"] != "GET":
            context["error"] = "Поддерживается только метод GET"
            return json_response(
                start_response,
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Поддерживается только метод GET"},
                headers=[("Allow", "GET")],
            )

        path = environ["PATH_INFO"]
        if path == "/health":
            return json_response(start_response, HTTPStatus.OK, {"status": "ok"})
        if path != "/report":
            context["error"] = "Адрес не найден"
            return json_response(
                start_response, HTTPStatus.NOT_FOUND, {"error": "Адрес не найден"}
            )

        try:
            teacher_id = authenticate(environ.get("HTTP_AUTHORIZATION", ""), tokens)
            user_id, class_id = parse_report_params(environ.get("QUERY_STRING", ""))
            authorize_class(data, teacher_id, class_id)
            report = build_report(data, user_id, class_id)
            return json_response(start_response, HTTPStatus.OK, report)
        except AuthenticationError as error:
            context["error"] = str(error)
            return json_response(
                start_response,
                HTTPStatus.UNAUTHORIZED,
                {"error": str(error)},
                headers=[("WWW-Authenticate", "Bearer")],
            )
        except AuthorizationError as error:
            context["error"] = str(error)
            return json_response(
                start_response, HTTPStatus.FORBIDDEN, {"error": str(error)}
            )
        except RequestError as error:
            context["error"] = str(error)
            return json_response(
                start_response, HTTPStatus.BAD_REQUEST, {"error": str(error)}
            )
        except Exception as error:
            context["error"] = str(error)
            print(f"Ошибка обработки запроса: {error}", file=sys.stderr)
            return json_response(
                start_response,
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Внутренняя ошибка сервера"},
            )

    def application(environ, start_response):
        started = perf_counter()
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        context = {"status": 500, "error": None}

        def capture_response(status, headers, exc_info=None):
            context["status"] = int(status.split(" ", 1)[0])
            return start_response(status, headers, exc_info)

        try:
            return handle_request(environ, capture_response, context)
        finally:
            event = {
                "timestamp": timestamp,
                "method": environ["REQUEST_METHOD"],
                "path": environ["PATH_INFO"],
                "status": context["status"],
                "duration_ms": round((perf_counter() - started) * 1000, 3),
                "error": context["error"],
            }
            log_request(logger, event)

    return application


def main() -> int:
    parser = argparse.ArgumentParser(description="Локальный HTTP API успеваемости")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--auth-file", type=Path, default=Path("auth.local.json"))
    parser.add_argument("--log-file", type=Path, default=Path("logs/requests.jsonl"))
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port должен быть от 0 до 65535")

    logger = None
    try:
        data = load_data(args.data_dir)
        tokens = load_tokens(args.auth_file, data)
        logger = create_request_logger(args.log_file)
        application = create_app(data, logger, tokens)
        with make_server(args.host, args.port, application) as server:
            host, port = server.server_address[:2]
            print(f"Сервер: http://{host}:{port}", flush=True)
            print("Остановка: Ctrl+C", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nСервер остановлен", flush=True)
    except KeyError as error:
        print(f"Ошибка данных: отсутствует поле {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, csv.Error) as error:
        print(f"Ошибка запуска сервера: {error}", file=sys.stderr)
        return 1
    finally:
        close_request_logger(logger)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
