import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from clips.core import tools
from clips.editor import pipeline
from clips.editor.llm import LLM, BudgetExceeded
from clips.editor.schema import CHIEF_SCHEMA, ChiefDecision, Prefilter, PREFILTER_SCHEMA
from clips.ingest import local_file
from clips.rights import registry

from test_ingest import make_clip

T0 = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)


def decision(**over):
    d = {
        "quelle": {"plattform": "twitch", "streamer": "Bob", "stream_id": "x", "kandidat_id": 1},
        "start": 5, "ende": 35,
        "rubrik": {"viral_potenzial": 8, "hook_staerke": 8, "payoff": 8, "verstaendlichkeit": 8, "originalitaetspotenzial": 6},
        "score_total": 78,
        "risiken": {k: 0.05 for k in ("cutscene_risk", "story_spoiler_risk", "gewalt_erste_15s", "musik_risk",
                                       "sexual_risk", "hassrede_risk", "dritte_personen_risk", "negativdarstellung_risk")},
        "hook_text": "POLIZEI JAGT IHN DURCHS DACH", "titel_de": "Bob fliegt durchs Dach", "titel_en": "Bob flies through roof",
        "beschreibung_de": "Clip: @bob (twitch)", "beschreibung_en": "Clip: @bob (twitch)",
        "hashtags": ["#gta6", "#gtavi", "#bob"], "zielplattformen": ["tiktok", "youtube"],
        "sprachvarianten": ["de", "en"], "entscheidung": "post", "begruendung": "starker Fail",
    }
    d.update(over)
    return d


VIS_OK = {"gameplay_sichtbar": True, "problem": "ok", "reason": "Verfolgungsjagd mit Minimap"}


class FakeClient:
    """Imitiert anthropic.Anthropic().messages.create."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        r = self.replies.pop(0)
        stop = "refusal" if r == "REFUSAL" else "end_turn"
        text = "" if r == "REFUSAL" else (r if isinstance(r, str) else json.dumps(r))
        return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=3000, output_tokens=400,
                                                     cache_read_input_tokens=0, cache_creation_input_tokens=0))


# ---------------------------------------------------------------- LLM-Hülle


def test_llm_retries_invalid_then_validates(conn, cfg):
    fc = FakeClient(["kein json", {"keep": True, "rough_score": 70, "reason": "Lachflash"}])
    out = LLM(conn, cfg, fc).structured(model="claude-haiku-5-5", purpose="prefilter", system="s",
                                       content=[{"type": "text", "text": "x"}], schema=PREFILTER_SCHEMA, out=Prefilter)
    assert out.keep and len(fc.calls) == 2
    assert fc.calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert "tool_choice" not in fc.calls[0] and "temperature" not in fc.calls[0]
    assert conn.execute("SELECT COUNT(*) FROM costs WHERE purpose = 'prefilter'").fetchone()[0] == 2


def test_llm_refusal_and_out_of_range(conn, cfg):
    llm = LLM(conn, cfg, FakeClient(["REFUSAL"]))
    assert llm.structured(model="claude-haiku-5-5", purpose="prefilter", system="s", content=[], schema={},
                          out=Prefilter) is None
    bad = {"keep": True, "rough_score": 400, "reason": "x"}
    llm = LLM(conn, cfg, FakeClient([bad, bad]))
    assert llm.structured(model="claude-haiku-5-5", purpose="prefilter", system="s", content=[], schema={},
                          out=Prefilter) is None


def test_llm_blocks_opus_and_budget(conn, cfg):
    from clips.core import costs

    with pytest.raises(costs.ModelNotAllowed):
        LLM(conn, cfg, FakeClient([])).structured(model="claude-opus-5-5", purpose="chief", system="", content=[],
                                                  schema={}, out=Prefilter)
    costs.record(conn, cfg, "claude-sonnet-5-5", "chief", usd=costs.daily_limit(cfg) / cfg.costs.usd_to_eur + 1)
    with pytest.raises(BudgetExceeded):
        LLM(conn, cfg, FakeClient([])).structured(model="claude-sonnet-5-5", purpose="chief", system="", content=[],
                                                  schema={}, out=Prefilter)


def test_schema_matches_model_fields():
    assert set(CHIEF_SCHEMA["properties"]) == set(ChiefDecision.model_fields)
    assert CHIEF_SCHEMA["additionalProperties"] is False


# ---------------------------------------------------------------- Prüfung im Code


def _allowed(conn, translation=False, langs=("de",)):
    sid = registry.add_streamer(conn, "twitch", "bob", "Bob", language="de", status="watch")
    pid = registry.add_permission(conn, sid, "direct_written", ["tiktok", "youtube"], list(langs), ["local_file"],
                                  evidence_url="x", valid_from=datetime(2026, 11, 1, tzinfo=UTC), translation_allowed=translation)
    registry.confirm(conn, pid)
    stream = {"streamer_id": sid, "platform": "twitch", "ingest_mode": "local_file"}
    return sid, stream


def test_validate_rejects_risks_and_short_and_fixes_languages(conn, cfg):
    _, stream = _allowed(conn)
    allowed = pipeline.permitted(conn, cfg, stream, T0)
    ok, _, fix = pipeline.validate_decision(cfg, ChiefDecision(**decision()), 45, allowed, "de")
    assert ok and fix["languages"] == ["de"] and fix["targets"] == ["tiktok", "youtube"]  # keine EN-Übersetzung erlaubt
    risky = decision(risiken={**decision()["risiken"], "cutscene_risk": 0.3})
    assert not pipeline.validate_decision(cfg, ChiefDecision(**risky), 45, allowed, "de")[0]
    weak = decision(rubrik={**decision()["rubrik"], "viral_potenzial": 2, "hook_staerke": 2})
    assert not pipeline.validate_decision(cfg, ChiefDecision(**weak), 45, allowed, "de")[0]
    short = decision(start=10, ende=15)
    assert "Länge" in pipeline.validate_decision(cfg, ChiefDecision(**short), 45, allowed, "de")[1]
    insta = decision(zielplattformen=["instagram"])
    assert not pipeline.validate_decision(cfg, ChiefDecision(**insta), 45, allowed, "de")[0]


# ---------------------------------------------------------------- Ende-zu-Ende mit Testvideo


@pytest.fixture
def ff(cfg):
    try:
        return tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")


def _candidate(conn, cfg, ff, tmp_path, recorded=T0):
    sid, _ = _allowed(conn)
    src = make_clip(ff, tmp_path / "src.mp4", 60)
    stream_id = local_file.register(conn, cfg, sid, src, recorded)
    return conn.execute(
        "INSERT INTO candidates (stream_id, t_start, t_end, signals_json, fused_score, status, peak_t) "
        "VALUES (?,?,?,?,?,'new',?)",
        (stream_id, recorded.timestamp() + 5, recorded.timestamp() + 50, json.dumps({"chat": 3.1}), 2.4,
         recorded.timestamp() + 35),
    ).lastrowid


def test_process_candidate_to_render(conn, cfg, ff, tmp_path):
    cid = _candidate(conn, cfg, ff, tmp_path)
    fc = FakeClient([VIS_OK, decision()])
    with httpx.Client() as http:
        assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, fc), http) == "approved_for_render"
    assert fc.calls[0]["model"] == cfg.editor.prefilter_model  # erst die billige Bildprüfung
    assert sum(1 for b in fc.calls[0]["messages"][0]["content"] if b["type"] == "image") == 6
    sent = fc.calls[1]["messages"][0]["content"]
    assert sum(1 for b in sent if b["type"] == "image") == 6  # sechs Standbilder
    payload = json.loads(sent[0]["text"])
    assert payload["erlaubnis"]["zielplattformen"] == ["tiktok", "youtube"] and payload["transkript"].startswith("nicht")
    assert payload["kampagne"] is None  # direkte Erlaubnis, keine Kampagne
    assert conn.execute("SELECT kind FROM jobs WHERE kind = ?", (pipeline.RENDER_JOB,)).fetchone()
    assert conn.execute("SELECT status FROM candidates WHERE id = ?", (cid,)).fetchone()[0] == "approved_for_render"


def test_process_rejects_before_release(conn, cfg, ff, tmp_path):
    cid = _candidate(conn, cfg, ff, tmp_path, recorded=datetime(2026, 11, 18, 9, tzinfo=UTC))  # vor 18.11. 11 Uhr UTC
    # Erlaubnis gilt ab T0-1 Tag, Aufnahme liegt davor → schon das Rechte-Gate verbietet
    assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, FakeClient([])), httpx.Client()) == "rejected_gate"


def test_process_chief_reject(conn, cfg, ff, tmp_path):
    cid = _candidate(conn, cfg, ff, tmp_path)
    fc = FakeClient([VIS_OK, decision(entscheidung="reject", begruendung="Cutscene")])
    assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, fc), httpx.Client()) == "rejected_chief"
    assert "Cutscene" in conn.execute("SELECT reject_reason FROM candidates WHERE id = ?", (cid,)).fetchone()[0]


def test_prefilter_score_below_cutoff_skips_chief(conn, cfg, ff, tmp_path, monkeypatch):
    cid = _candidate(conn, cfg, ff, tmp_path)
    words = {"words": [{"w": w, "s": 1 + i * 0.4, "e": 1.3 + i * 0.4} for i, w in enumerate("na gut dann halt".split())]}
    monkeypatch.setattr(pipeline.asr, "transcribe", lambda *a, **k: words)
    cutoff = cfg.editor.prefilter_min_score
    fc = FakeClient([{"keep": True, "rough_score": 30, "reason": "eher Gerede"}])
    with httpx.Client() as http:
        assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, fc), http) == "rejected_prefilter"
    assert len(fc.calls) == 1  # kein teurer Chefredakteur-Aufruf
    assert f"unter {cutoff}" in conn.execute("SELECT reject_reason FROM candidates WHERE id = ?", (cid,)).fetchone()[0]


def test_visual_check_rejects_menu_before_chief(conn, cfg, ff, tmp_path):
    cid = _candidate(conn, cfg, ff, tmp_path)
    fc = FakeClient([{"gameplay_sichtbar": False, "problem": "menue", "reason": "Grafikeinstellungen"}])
    assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, fc), httpx.Client()) == "rejected_prefilter"
    assert len(fc.calls) == 1  # kein Sonnet-Aufruf
    reason = conn.execute("SELECT reject_reason FROM candidates WHERE id = ?", (cid,)).fetchone()[0]
    assert reason.startswith("Bildprüfung (menue)")
    assert conn.execute("SELECT purpose FROM costs").fetchone()[0] == "bildcheck"
