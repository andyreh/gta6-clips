"""Strukturierte JSON-Logs; Werte aus Geheimnis-Variablen werden geschwärzt (R6)."""

from __future__ import annotations

import json
import logging
import os
import sys

from clips.core.config import SECRET_ENV_VARS

_STD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


def _secrets() -> list[str]:
    return [v for k in SECRET_ENV_VARS if len(v := os.environ.get(k, "").strip()) >= 6]


def redact(text: str) -> str:
    for value in _secrets():
        text = text.replace(value, "***")
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "at": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        data.update({k: v for k, v in record.__dict__.items() if k not in _STD})
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return redact(json.dumps(data, ensure_ascii=False, default=str))


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx loggt sonst URLs inklusive Bot-Token
    logging.getLogger("httpx").setLevel(logging.WARNING)
