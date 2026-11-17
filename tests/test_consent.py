from pathlib import Path

from clips.core.telegram import handle_callback
from clips.editor.llm import LLM
from clips.rights import consent, registry

from test_editor import FakeClient

YES = {"zustimmung": True, "absender": "PapaPlatte", "plattformen": ["tiktok"], "uebersetzung_erlaubt": False,
       "zusammenschnitte_erlaubt": False, "einschraenkungen": "keine Clips aus Privat-Streams", "editor_eingetragen": None,
       "begruendung": "Antwort „Ja klar, aber nur TikTok“."}


def _shot(tmp_path):
    p = tmp_path / "zusage.jpg"
    p.write_bytes(b"\xff\xd8\xff\xe0fakejpeg")
    return p


def test_caption_parsing():
    assert consent.parse_caption("zusage twitch:PapaPlatte") == ("twitch", "papaplatte")
    assert consent.parse_caption("/zusage kick:abc_1") == ("kick", "abc_1")
    assert consent.parse_caption("hallo") is None and consent.parse_caption(None) is None


def test_screenshot_creates_draft_with_restrictions(conn, cfg, tmp_path):
    pid, text = consent.from_screenshot(conn, cfg, LLM(conn, cfg, FakeClient([YES])), "twitch", "papaplatte", _shot(tmp_path))
    p = registry.get_permission(conn, pid)
    assert p["kind"] == "direct_written" and p["target_platforms"] == '["tiktok"]' and p["confirmed_by_owner_at"] is None
    assert p["ingest_modes"] == '["official", "recorder"]' and Path(p["evidence_path"]).exists()
    assert "Privat-Streams" in p["notes"] and "tiktok" in text
    assert "aktiv" in handle_callback(conn, f"confirm:perm:{pid}")


def test_no_clear_consent_creates_nothing(conn, cfg, tmp_path):
    no = {**YES, "zustimmung": False, "begruendung": "Streamer fragt erst nach Details."}
    pid, text = consent.from_screenshot(conn, cfg, LLM(conn, cfg, FakeClient([no])), "twitch", "x", _shot(tmp_path))
    assert pid is None and "Keine klare Zustimmung" in text
    assert conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0] == 0


def test_discard_button(conn, cfg, tmp_path):
    pid, _ = consent.from_screenshot(conn, cfg, LLM(conn, cfg, FakeClient([YES])), "kick", "abc", _shot(tmp_path))
    assert registry.get_permission(conn, pid)["ingest_modes"] == '["recorder"]'
    assert "verworfen" in handle_callback(conn, f"discard:perm:{pid}")
    assert registry.get_permission(conn, pid)["revoked_at"]
