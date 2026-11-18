"""Regel-Vorschlag Punkt 1: öffentliche Clip-Erlaubnis in der Kanal-Beschreibung → Entwurf → Andys Knopf."""

from datetime import UTC, datetime

from clips.core.telegram import handle_callback
from clips.discovery import LiveStream
from clips.rights import public_policy as pp
from clips.rights import registry


def test_detect_positive_negative_and_platforms():
    assert pp.detect("Clips sind erlaubt, gerne mit Credit!").targets == ["tiktok", "youtube", "instagram"]
    assert pp.detect("Feel free to clip my streams and post them, just credit me").targets
    assert pp.detect("Ihr dürft gerne Clips machen, aber nicht auf YouTube").targets == ["tiktok", "instagram"]
    assert pp.detect("Clipper sind willkommen – nur TikTok bitte").targets == ["tiktok"]
    for text in ("Keine Clips ohne Absprache", "Clips erlaubt, aber kein Reupload", "feel free to clip, but ask me before",
                 "Clips sind nicht erlaubt", "Business: mail@example.de", "", None):
        assert pp.detect(text) is None, text


def _stream(login, uid, viewers=400, lang="de"):
    return LiveStream(platform="twitch", stream_id=f"s{uid}", user_id=uid, login=login, display_name=login.title(),
                      title="GTA 6", viewer_count=viewers, language=lang, started_at=datetime(2026, 11, 18, tzinfo=UTC),
                      game="Grand Theft Auto VI")


class FakeTwitch:
    def game_id(self, name):
        return "g6" if name == "Grand Theft Auto VI" else None

    def streams(self, **kw):
        return [_stream("clipfreund", "u1"), _stream("strikt", "u2"), _stream("winzig", "u3", viewers=10),
                _stream("spanisch", "u4", lang="es")]

    def users(self, ids):
        texts = {"u1": "Hi! Clips sind erwünscht 🙂", "u2": "Keine Clips ohne Absprache", "u3": "clips erlaubt",
                 "u4": "clips allowed"}
        return [{"id": i, "description": texts[i]} for i in ids]


async def test_scan_proposes_draft_and_confirm_activates(conn, cfg):
    sent = []

    async def notify(text, buttons):
        sent.append((text, buttons))

    assert await pp.scan(conn, cfg, FakeTwitch(), notify) == 1
    text, buttons = sent[0]
    assert "Clipfreund" in text and "erwünscht" in text and buttons[1][1].startswith("discard:perm:")
    pid = int(buttons[0][1].split(":")[2])
    p = registry.get_permission(conn, pid)
    assert p["kind"] == "public_statement" and p["confirmed_by_owner_at"] is None and p["evidence_path"]
    assert await pp.scan(conn, cfg, FakeTwitch(), notify) == 0  # jeder Kanal höchstens einmal pro Woche
    assert "aktiv" in handle_callback(conn, f"confirm:perm:{pid}")
    s = conn.execute("SELECT status FROM streamers WHERE login = 'clipfreund'").fetchone()
    assert s["status"] == "allowed"
