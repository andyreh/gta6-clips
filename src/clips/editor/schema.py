"""Ausgabeformate von Vorfilter und Chefredakteur (Handoff Abschnitt 7).

`*_SCHEMA` geht als `output_config.format` an die API (ohne Zahlen-/Längengrenzen, die das
Strukturformat nicht kennt); die pydantic-Modelle prüfen danach alle Grenzen im Code.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RISKS = ("cutscene_risk", "story_spoiler_risk", "gewalt_erste_15s", "musik_risk", "sexual_risk",
         "hassrede_risk", "dritte_personen_risk", "negativdarstellung_risk")
RUBRIC = ("viral_potenzial", "hook_staerke", "payoff", "verstaendlichkeit", "originalitaetspotenzial")
WEIGHTS = (0.30, 0.25, 0.20, 0.15, 0.10)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Prefilter(_M):
    keep: bool
    rough_score: int = Field(ge=0, le=100)
    reason: str = Field(max_length=300)


VISUAL_PROBLEMS = ("ok", "menue", "ladebildschirm", "irl", "nur_facecam", "cutscene", "anderes_spiel", "sonstiges")


class VisualCheck(_M):
    """Bildvorprüfung (Haiku): ist auf den Standbildern überhaupt GTA-6-Gameplay zu sehen?"""
    gameplay_sichtbar: bool
    problem: Literal[VISUAL_PROBLEMS]
    reason: str = Field(max_length=300)

    @field_validator("reason", mode="before")
    @classmethod
    def _kuerzen(cls, v):
        return v[:300] if isinstance(v, str) else v


class Quelle(_M):
    plattform: str
    streamer: str
    stream_id: str
    kandidat_id: int


class Rubrik(_M):
    viral_potenzial: int = Field(ge=0, le=10)
    hook_staerke: int = Field(ge=0, le=10)
    payoff: int = Field(ge=0, le=10)
    verstaendlichkeit: int = Field(ge=0, le=10)
    originalitaetspotenzial: int = Field(ge=0, le=10)

    def total(self) -> int:
        return round(10 * sum(w * getattr(self, k) for k, w in zip(RUBRIC, WEIGHTS)))


class Risiken(_M):
    cutscene_risk: float = Field(ge=0, le=1)
    story_spoiler_risk: float = Field(ge=0, le=1)
    gewalt_erste_15s: float = Field(ge=0, le=1)
    musik_risk: float = Field(ge=0, le=1)
    sexual_risk: float = Field(ge=0, le=1)
    hassrede_risk: float = Field(ge=0, le=1)
    dritte_personen_risk: float = Field(ge=0, le=1)
    negativdarstellung_risk: float = Field(ge=0, le=1)


Platform = Literal["tiktok", "youtube", "instagram", "snapchat"]


class ChiefDecision(_M):
    quelle: Quelle
    start: float
    ende: float
    rubrik: Rubrik
    score_total: int = Field(ge=0, le=100)
    risiken: Risiken
    hook_text: str = Field(max_length=60)
    kontextzeile: str | None = Field(default=None, max_length=70)
    titel_de: str = Field(max_length=90)
    titel_en: str = Field(max_length=90)
    beschreibung_de: str = Field(max_length=300)
    beschreibung_en: str = Field(max_length=300)
    hashtags: list[str] = Field(min_length=1, max_length=5)  # Prompt verlangt 3–5; zu wenige kosten keinen Neuversuch
    zoom_punkte: list[float] = Field(default_factory=list, max_length=3)
    layout_empfehlung: Literal["split_facecam", "gameplay_blurpad", "gameplay_crop"] | None = None
    zielplattformen: list[Platform]
    sprachvarianten: list[Literal["de", "en"]]
    entscheidung: Literal["post", "reject"]
    begruendung: str = Field(max_length=400)

    @field_validator("begruendung", mode="before")
    @classmethod
    def _kuerzen(cls, v):
        # Nur Erklärtext: zu lang ist kein Grund, die ganze Entscheidung zu verwerfen
        return v[:400] if isinstance(v, str) else v


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required if required is not None else list(props),
            "additionalProperties": False}


PREFILTER_SCHEMA = _obj({"keep": {"type": "boolean"}, "rough_score": {"type": "integer"}, "reason": {"type": "string"}})
VISUAL_SCHEMA = _obj({"gameplay_sichtbar": {"type": "boolean"},
                      "problem": {"type": "string", "enum": list(VISUAL_PROBLEMS)}, "reason": {"type": "string"}})

_platforms = {"type": "array", "items": {"type": "string", "enum": ["tiktok", "youtube", "instagram", "snapchat"]}}
CHIEF_SCHEMA = _obj(
    {
        "quelle": _obj({"plattform": {"type": "string"}, "streamer": {"type": "string"},
                        "stream_id": {"type": "string"}, "kandidat_id": {"type": "integer"}}),
        "start": {"type": "number", "description": "Sekunden relativ zum Kandidatenfenster"},
        "ende": {"type": "number"},
        "rubrik": _obj({k: {"type": "integer"} for k in RUBRIC}),
        "score_total": {"type": "integer"},
        "risiken": _obj({k: {"type": "number"} for k in RISKS}),
        "hook_text": {"type": "string"},
        "kontextzeile": {"type": "string"},
        "titel_de": {"type": "string"}, "titel_en": {"type": "string"},
        "beschreibung_de": {"type": "string"}, "beschreibung_en": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "zoom_punkte": {"type": "array", "items": {"type": "number"}},
        "layout_empfehlung": {"type": "string", "enum": ["split_facecam", "gameplay_blurpad", "gameplay_crop"]},
        "zielplattformen": _platforms,
        "sprachvarianten": {"type": "array", "items": {"type": "string", "enum": ["de", "en"]}},
        "entscheidung": {"type": "string", "enum": ["post", "reject"]},
        "begruendung": {"type": "string"},
    },
    required=["quelle", "start", "ende", "rubrik", "score_total", "risiken", "hook_text", "titel_de", "titel_en",
              "beschreibung_de", "beschreibung_en", "hashtags", "zielplattformen", "sprachvarianten",
              "entscheidung", "begruendung"],
)
