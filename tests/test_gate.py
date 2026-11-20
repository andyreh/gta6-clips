import json

import httpx
import pytest

from clips.core import jobs, tools
from clips.core.audit import audit
from clips.core.kinds import MODE_AUTO_FLAG, PUBLISH_JOB
from clips.core.telegram import handle_callback, handle_command
from clips.editor import pipeline
from clips.editor.llm import LLM
from clips.gate import checks
from clips.gate import jobs as gate_jobs
from clips.render import jobs as render_jobs
from clips.rights import registry

from test_editor import VIS_OK, FakeClient, _candidate, decision

NO_FACE = {"facecam": {"found": False, "x": 0, "y": 0, "w": 0, "h": 0}, "chat": {"found": False, "x": 0, "y": 0, "w": 0, "h": 0}}


@pytest.fixture
def ff(cfg):
    try:
        return tools.ffmpeg(cfg)
    except tools.ToolError:
        pytest.skip("ffmpeg fehlt")


def _clip(conn, cfg, ff, tmp_path, transcript=None, **over):
    cid = _candidate(conn, cfg, ff, tmp_path)
    with httpx.Client() as http:
        assert pipeline.process(conn, cfg, cid, LLM(conn, cfg, FakeClient([VIS_OK, decision(**over)])), http) == "approved_for_render"
    if transcript:
        conn.execute("UPDATE candidates SET transcript_json = ? WHERE id = ?", (json.dumps(transcript), cid))
    [clip_id] = render_jobs.render_candidate(conn, cfg, cid, LLM(conn, cfg, FakeClient([NO_FACE])))
    return cid, clip_id


def _words(text, start=5.0):
    return {"words": [{"w": w, "s": start + i * 0.4, "e": start + i * 0.4 + 0.3} for i, w in enumerate(text.split())]}


def test_gate_passes_clean_clip(conn, cfg, ff, tmp_path):
    _, clip_id = _clip(conn, cfg, ff, tmp_path, transcript=_words("nein nein was macht der da"))
    assert checks.evaluate(conn, cfg, clip_id) == "pass"
    gate = json.loads(conn.execute("SELECT gate_json FROM clips WHERE id = ?", (clip_id,)).fetchone()[0])
    assert len(gate["checks"]) == 11 and gate["result"] == "pass"
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action LIKE 'gate.%'").fetchone()[0] == 11


def test_gate_fails_on_revoked_rights(conn, cfg, ff, tmp_path):
    _, clip_id = _clip(conn, cfg, ff, tmp_path)
    for p in registry.list_permissions(conn):
        registry.revoke(conn, p["id"], "Test")
    assert checks.evaluate(conn, cfg, clip_id) == "fail"


def test_gate_hate_speech_and_early_curse(conn, cfg, ff, tmp_path):
    _, clip_id = _clip(conn, cfg, ff, tmp_path, transcript=_words("fuck was war das"))
    assert checks.evaluate(conn, cfg, clip_id) == "review"


def test_gate_music_review_and_fail(conn, cfg, ff, tmp_path):
    r = {**decision()["risiken"], "musik_risk": 0.35}
    _, clip_id = _clip(conn, cfg, ff, tmp_path, risiken=r)
    assert checks.evaluate(conn, cfg, clip_id) == "review"


def test_gate_duplicate(conn, cfg, ff, tmp_path):
    cid, clip_id = _clip(conn, cfg, ff, tmp_path)
    assert checks.evaluate(conn, cfg, clip_id) == "pass"
    # zweiter Clip aus demselben Fenster
    conn.execute("INSERT INTO clips (candidate_id, permission_id, language, file_path, duration, gate_json) "
                 "SELECT candidate_id, permission_id, language, file_path, duration, gate_json FROM clips WHERE id = ?", (clip_id,))
    dup_id = conn.execute("SELECT MAX(id) FROM clips").fetchone()[0]
    assert checks.evaluate(conn, cfg, dup_id) == "fail"


def test_letterbox_detected(cfg, ff, tmp_path):
    src = tmp_path / "box.mp4"
    tools.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=10:duration=4",
               "-vf", "crop=1280:540,pad=1280:720:0:90:black", "-c:v", "libx264", "-preset", "ultrafast", str(src)])
    assert checks._letterboxed(cfg, src, 0, 4)


async def test_review_mode_sends_video_and_approve_enqueues_publish(conn, cfg, ff, tmp_path):
    _, clip_id = _clip(conn, cfg, ff, tmp_path)
    sent = []

    async def send_video(path, caption, buttons):
        sent.append((path, caption, buttons))

    async def notify(text, buttons):
        pass

    handler = gate_jobs.make_handlers(conn, cfg, send_video, notify)["gate.clip"]
    await handler({"clip_id": clip_id})
    path, caption, buttons = sent[0]
    assert path.exists() and "Hook: POLIZEI" in caption and buttons[0] == ("Freigeben", f"approve:clip:{clip_id}")
    assert "freigegeben" in handle_callback(conn, f"approve:clip:{clip_id}")
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (PUBLISH_JOB,)).fetchone()
    assert "schon entschieden" in handle_callback(conn, f"reject:clip:{clip_id}")
    assert gate_jobs.review_stats(conn) == (1, 0)


async def test_auto_mode_skips_review(conn, cfg, ff, tmp_path):
    _, clip_id = _clip(conn, cfg, ff, tmp_path)
    handle_command(conn, cfg, "auto")
    sent = []

    async def send_video(*a):
        sent.append(a)

    await gate_jobs.make_handlers(conn, cfg, send_video, None)["gate.clip"]({"clip_id": clip_id})
    assert sent == [] and conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (PUBLISH_JOB,)).fetchone()
    assert "Freigabe-Modus" in handle_command(conn, cfg, "review")[0]


async def test_campaign_clips_auto_after_ten_approvals(conn, cfg, ff, tmp_path, monkeypatch):
    _, clip_id = _clip(conn, cfg, ff, tmp_path)
    perm_id = conn.execute("SELECT permission_id FROM clips WHERE id = ?", (clip_id,)).fetchone()[0]
    camp = conn.execute("INSERT INTO campaigns (source, external_id, title, url, status) "
                        "VALUES ('content_rewards', 'c9', 'X', 'https://x', 'active')").lastrowid
    conn.execute("UPDATE permissions SET kind = 'campaign', campaign_id = ?, disclosure_required = 1 WHERE id = ?",
                 (camp, perm_id))

    def approved_other():
        other = conn.execute("INSERT INTO clips (candidate_id, permission_id, language, file_path, duration, gate_json) "
                             "SELECT candidate_id, permission_id, language, file_path, duration, gate_json FROM clips "
                             "WHERE id = ?", (clip_id,)).lastrowid
        audit(conn, "andy", "review.approve", f"clip:{other}", "approve")

    for _ in range(9):
        approved_other()
    assert not gate_jobs.campaign_auto(conn, cfg, clip_id)
    approved_other()
    assert gate_jobs.campaign_auto(conn, cfg, clip_id)
    monkeypatch.setattr(gate_jobs, "evaluate", lambda *a: "pass")
    sent = []

    async def send_video(path, caption, buttons):
        sent.append((caption, buttons))

    await gate_jobs.make_handlers(conn, cfg, send_video, None)["gate.clip"]({"clip_id": clip_id})
    caption, buttons = sent[0]
    assert caption.startswith("Automatisch freigegeben") and buttons == [("Nicht posten", f"cancel:clip:{clip_id}")]
    assert conn.execute("SELECT approved_by FROM clips WHERE id = ?", (clip_id,)).fetchone()[0] == "auto-kampagne"
    assert conn.execute("SELECT 1 FROM jobs WHERE kind = ?", (PUBLISH_JOB,)).fetchone()
    assert "gestoppt" in handle_callback(conn, f"cancel:clip:{clip_id}")
    assert not gate_jobs.campaign_auto(conn, cfg, clip_id)  # Stopp zählt als Ablehnung → wieder Freigabe-Modus
