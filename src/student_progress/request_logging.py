import json
import logging
from pathlib import Path


def create_request_logger(path: Path) -> logging.Logger:
    """Открыть JSONL-журнал в режиме добавления записей."""
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.Logger("student_progress.requests", level=logging.INFO)
    logger.propagate = False
    handler = logging.FileHandler(path, mode="a", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    return logger


def log_request(logger: logging.Logger | None, event: dict) -> None:
    if logger is not None:
        logger.info(json.dumps(event, ensure_ascii=False, allow_nan=False))


def close_request_logger(logger: logging.Logger | None) -> None:
    if logger is not None:
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)
