"""R1: Standard ist „verboten“ für jede fehlende/abgelaufene/unbestätigte Kombination."""

from datetime import UTC, datetime, timedelta

import pytest

from clips.core.config import ROOT
from clips.rights import registry
from clips.rights.registry import RightsError, check

REC = datetime(2026, 11, 19, 20, 0, tzinfo=UTC)  # Aufnahme nach dem Release
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def streamer(conn, platform="twitch", login="testchan"):
    return registry.add_streamer(conn, platform, login, language="de", status="watch")


def campaign(conn, status="active"):
    return conn.execute(
        "INSERT INTO campaigns (external_id, source, title, pay_model, status) VALUES ('x1','content_rewards','T','cpm',?)",
        (status,),
    ).lastrowid


def perm(conn, sid, confirm=True, **kw):
    args = dict(
        kind="direct_written",
        target_platforms=["tiktok", "youtube"],
        languages=["de"],
        ingest_modes=["official"],
        evidence_url="https://example.org/zusage",
        valid_from=datetime(2026, 11, 16, tzinfo=UTC),
    )
    args.update(kw)
    pid = registry.add_permission(conn, sid, **args)
    if confirm:
        registry.confirm(conn, pid)
    return pid


def chk(conn, sid, **kw):
    args = dict(source_platform="twitch", target_platform="tiktok", language="de",
                recorded_at=REC, ingest_mode="official", now=NOW)
    args.update(kw)
    return check(conn, sid, **args)


# ---------------------------------------------------------------- erlaubt


def test_valid_confirmed_permission_allows(conn):
    sid = streamer(conn)
    pid = perm(conn, sid)
    d = chk(conn, sid)
    assert d.allowed and d.permission_id == pid
    assert d.rules.credit_required and not d.rules.disclosure_required


# ---------------------------------------------------------------- verboten


def test_unknown_streamer_denied(conn):
    assert not chk(conn, 999).allowed


def test_no_permission_denied(conn):
    assert not chk(conn, streamer(conn)).allowed


def test_unconfirmed_permission_denied(conn):
    sid = streamer(conn)
    perm(conn, sid, confirm=False)
    d = chk(conn, sid)
    assert not d.allowed and "nicht von Andy bestätigt" in d.reason


def test_revoked_denied(conn):
    sid = streamer(conn)
    pid = perm(conn, sid)
    registry.revoke(conn, pid, "Test")
    assert not chk(conn, sid).allowed


def test_expired_denied(conn):
    sid = streamer(conn)
    perm(conn, sid, valid_until=NOW - timedelta(seconds=1))
    assert not chk(conn, sid).allowed


def test_not_yet_valid_denied(conn):
    sid = streamer(conn)
    perm(conn, sid, valid_from=NOW + timedelta(days=1))
    assert not chk(conn, sid).allowed


def test_footage_window_enforced(conn):
    sid = streamer(conn)
    perm(conn, sid, footage_from=datetime(2026, 11, 19, tzinfo=UTC), footage_until=datetime(2026, 11, 19, 12, tzinfo=UTC))
    assert not chk(conn, sid, recorded_at=datetime(2026, 11, 18, 23, tzinfo=UTC)).allowed
    assert not chk(conn, sid, recorded_at=datetime(2026, 11, 19, 12, tzinfo=UTC)).allowed
    assert chk(conn, sid, recorded_at=datetime(2026, 11, 19, 6, tzinfo=UTC)).allowed


@pytest.mark.parametrize("field,value", [
    ("target_platform", "instagram"),
    ("language", "en"),
    ("ingest_mode", "local_file"),
])
def test_unlisted_dimension_denied(conn, field, value):
    sid = streamer(conn)
    perm(conn, sid)
    assert not chk(conn, sid, **{field: value}).allowed


@pytest.mark.parametrize("field,value", [
    ("target_platform", "x"),
    ("language", "fr"),
    ("ingest_mode", "yt-dlp"),
    ("source_platform", "facebook"),
])
def test_unknown_values_denied(conn, field, value):
    sid = streamer(conn)
    perm(conn, sid)
    assert not chk(conn, sid, **{field: value}).allowed


def test_wrong_source_platform_denied(conn):
    sid = streamer(conn)
    perm(conn, sid)
    assert not chk(conn, sid, source_platform="kick").allowed


def test_recorder_needs_global_switch(conn):
    sid = streamer(conn)
    perm(conn, sid, kind="campaign", campaign_id=campaign(conn), ingest_modes=["official", "recorder"])
    assert not chk(conn, sid, ingest_mode="recorder").allowed
    assert chk(conn, sid, ingest_mode="recorder", allow_recorder=True).allowed


def test_recorder_for_campaigns_consent_and_public_policy(conn):
    sid = streamer(conn)
    perm(conn, sid, ingest_modes=["official", "recorder"])  # direct_written: seit 17.11. erlaubt (D2)
    assert chk(conn, sid, ingest_mode="recorder", allow_recorder=True).allowed
    sid2 = streamer(conn, login="publicchan")
    perm(conn, sid2, kind="public_statement", ingest_modes=["recorder"])  # seit 18.11.: zählt wie eine Zusage
    assert chk(conn, sid2, ingest_mode="recorder", allow_recorder=True).allowed


def test_recorder_needs_permission_even_with_switch(conn):
    sid = streamer(conn)
    perm(conn, sid)  # nur official
    assert not chk(conn, sid, ingest_mode="recorder", allow_recorder=True).allowed


def test_youtube_never_downloaded(conn):
    sid = streamer(conn, platform="youtube", login="yt")
    perm(conn, sid, ingest_modes=["official", "recorder", "local_file"])
    assert not chk(conn, sid, source_platform="youtube", ingest_mode="official").allowed
    assert not chk(conn, sid, source_platform="youtube", ingest_mode="recorder", allow_recorder=True).allowed
    assert chk(conn, sid, source_platform="youtube", ingest_mode="local_file").allowed


def test_blocked_status_denied(conn):
    sid = streamer(conn)
    perm(conn, sid)
    conn.execute("UPDATE streamers SET status = 'blocked' WHERE id = ?", (sid,))
    assert not chk(conn, sid).allowed


def test_block_streamer_revokes_and_denies(conn):
    sid = streamer(conn)
    pid = perm(conn, sid)
    registry.block_streamer(conn, sid, "Löschaufforderung")
    assert not chk(conn, sid).allowed
    assert registry.get_permission(conn, pid)["revoked_at"] is not None
    pid2 = perm(conn, sid, confirm=False)
    with pytest.raises(RightsError):
        registry.confirm(conn, pid2)


def test_naive_timestamp_denied(conn):
    sid = streamer(conn)
    perm(conn, sid)
    assert not chk(conn, sid, recorded_at=datetime(2026, 11, 19, 20, 0)).allowed


def test_corrupt_list_denied(conn):
    sid = streamer(conn)
    pid = perm(conn, sid)
    conn.execute("UPDATE permissions SET target_platforms = 'kaputt' WHERE id = ?", (pid,))
    assert not chk(conn, sid).allowed


def test_db_error_denied(conn):
    sid = streamer(conn)
    perm(conn, sid)
    conn.execute("DROP TABLE campaigns")
    assert not chk(conn, sid).allowed


# ---------------------------------------------------------------- Kampagnen


def test_campaign_must_be_active(conn):
    sid = streamer(conn)
    cid = campaign(conn, status="joined")
    perm(conn, sid, kind="campaign", campaign_id=cid)  # Bestätigen aktiviert die Kampagne
    d = chk(conn, sid)
    assert d.allowed and d.rules.disclosure_required and d.rules.campaign_id == cid
    for status in ("joined", "exhausted", "ended", "seen"):
        conn.execute("UPDATE campaigns SET status = ? WHERE id = ?", (status, cid))
        assert not chk(conn, sid).allowed


def test_confirm_refuses_dead_campaign(conn):
    sid = streamer(conn)
    cid = campaign(conn, status="exhausted")
    pid = perm(conn, sid, confirm=False, kind="campaign", campaign_id=cid)
    with pytest.raises(RightsError):
        registry.confirm(conn, pid)


def test_campaign_forces_disclosure(conn):
    sid = streamer(conn)
    cid = campaign(conn)
    with pytest.raises(RightsError):
        perm(conn, sid, kind="campaign", campaign_id=cid, disclosure_required=False)
    pid = perm(conn, sid, kind="campaign", campaign_id=cid)
    assert registry.get_permission(conn, pid)["disclosure_required"] == 1


def test_campaign_preferred_over_direct(conn):
    sid = streamer(conn)
    perm(conn, sid)
    cpid = perm(conn, sid, kind="campaign", campaign_id=campaign(conn))
    assert chk(conn, sid).permission_id == cpid


# ---------------------------------------------------------------- Pflege


def test_evidence_required(conn):
    sid = streamer(conn)
    with pytest.raises(RightsError):
        perm(conn, sid, evidence_url=None)


def test_evidence_file_stored_by_hash(conn, tmp_path):
    f = tmp_path / "zusage.png"
    f.write_bytes(b"screenshot")
    stored = registry.store_evidence(f, tmp_path / "evidence")
    assert stored.endswith(".png") and (tmp_path / "evidence").exists()
    with pytest.raises(RightsError):
        registry.store_evidence(tmp_path / "fehlt.png", tmp_path / "evidence")


def test_status_allowed_not_settable_directly(conn):
    with pytest.raises(RightsError):
        registry.add_streamer(conn, "twitch", "x", status="allowed")


def test_confirm_sets_allowed_and_audits(conn):
    sid = streamer(conn)
    pid = perm(conn, sid)
    assert conn.execute("SELECT status FROM streamers WHERE id = ?", (sid,)).fetchone()[0] == "allowed"
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'rights.confirm' AND subject = ?",
                        (f"permission:{pid}",)).fetchone()[0] == 1


def test_check_is_audited(conn):
    sid = streamer(conn)
    chk(conn, sid)
    row = conn.execute("SELECT decision FROM audit_log WHERE action = 'rights.check' ORDER BY id DESC").fetchone()
    assert row["decision"] == "deny"


# ---------------------------------------------------------------- Seed


def test_seed_imports_nothing_active(conn):
    result = registry.import_seed(conn, ROOT / "config" / "seed.yaml")
    assert result["added"] >= 15
    assert conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0] == 0
    statuses = {r[0] for r in conn.execute("SELECT DISTINCT status FROM streamers")}
    assert statuses <= {"watch", "blocked"}
    for s in registry.list_streamers(conn):
        assert not chk(conn, s["id"], source_platform=s["platform"]).allowed
    again = registry.import_seed(conn, ROOT / "config" / "seed.yaml")
    assert again["added"] == 0


def test_seed_rejects_permissions_and_allowed(conn, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("permissions: [{x: 1}]\n")
    with pytest.raises(RightsError):
        registry.import_seed(conn, bad)
    bad.write_text("streamers: [{platform: twitch, login: a, status: allowed}]\n")
    with pytest.raises(RightsError):
        registry.import_seed(conn, bad)
