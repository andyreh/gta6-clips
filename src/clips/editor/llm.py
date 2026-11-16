"""Claude-Aufrufe mit Strukturausgabe, Kostenzählung, Kostenbremse und einer Wiederholung bei Schemafehlern.

Nur Haiku und Sonnet (Kostenzähler lehnt alles andere ab). System-Prompts werden gecacht.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from clips.core import costs
from clips.core.config import Config

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class BudgetExceeded(RuntimeError):
    pass


class LLM:
    def __init__(self, conn: sqlite3.Connection, cfg: Config, client: Any | None = None):
        self.conn, self.cfg = conn, cfg
        self.client = client or anthropic.Anthropic()

    def structured(
        self,
        *,
        model: str,
        purpose: str,
        system: str,
        content: list[dict],
        schema: dict,
        out: type[T],
        effort: str = "low",
        max_tokens: int = 4000,
    ) -> T | None:
        """Gibt das validierte Ergebnis zurück, oder None bei Ablehnung/zweimal ungültiger Ausgabe."""
        costs.ensure_allowed(model)
        for attempt in (1, 2):
            if not costs.may_spend(self.conn, self.cfg, purpose):
                raise BudgetExceeded(f"Tageslimit erreicht ({purpose})")
            resp = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": content}],
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            )
            costs.record_claude_usage(self.conn, self.cfg, model, purpose, resp.usage)
            if resp.stop_reason == "refusal":
                log.warning("llm_refusal", extra={"purpose": purpose})
                return None
            text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
            try:
                return out.model_validate(json.loads(text))
            except (ValueError, ValidationError) as exc:
                log.warning("llm_invalid_output", extra={"purpose": purpose, "attempt": attempt, "error": str(exc)[:300]})
        return None
