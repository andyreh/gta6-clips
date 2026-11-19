"""M2: Eine simulierte neue Kampagne erscheint binnen eines Zyklus in Telegram und erlaubt
nach Bestätigung `rights.check` für ihren Streamer und ihr Zeitfenster."""

import json
from datetime import UTC, datetime

import httpx

from clips.campaigns import monitor
from clips.campaigns.sources import clyper, content_rewards, http_client, ssemble, vyro
from clips.core import jobs
from clips.core.telegram import handle_callback
from clips.rights import registry


def flight_page(payload: str) -> str:
    """Baut eine Seite wie Next.js sie ausliefert (Flight-Daten als JS-String)."""
    return f'<html><script>self.__next_f.push([1,{json.dumps(payload)}])</script></html>'


def cr_campaign(cid, title, desc="", brand="Reach", budget_left=900.0, progress=10.0):
    return {"campaign": {
        "id": cid, "title": title, "description": desc, "brand": brand, "type": "cpm", "payoutSortRaw": 1.5,
        "availableBudgetRaw": budget_left, "budgetTotalRaw": 1000, "progressPercentage": progress,
        "platforms": ["tiktok", "youtube"], "ratePer1kLabel": "$$1.50",
    }}


def cr_page(*campaigns):
    body = "".join("4:" + json.dumps(c, separators=(",", ":")) + "\n" for c in campaigns)
    return flight_page(body)


def clyper_page(now=(), ended=(), names=None):
    groups = [
        {"id": "now", "name": "Paying clippers now", "text": "", "items": [{"slug": s, "kind": "streamers", "card": "$L1"} for s in now]},
        {"id": "ended", "name": "Programs that ended", "text": "", "items": [{"slug": s, "kind": "streamers", "card": "$L2"} for s in ended]},
    ]
    items = ",".join(
        f'{{"@type":"ListItem","name":"{n}","url":"https://www.clyper.io/clipping-programs/{s}"}}'
        for s, n in (names or {}).items()
    )
    ld = f'<script type="application/ld+json">{{"itemListElement":[{items}]}}</script>'
    return ld + flight_page('5:{"groups":' + json.dumps(groups, separators=(",", ":")) + "}\n")


def transport(pages: dict[str, str]):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=pages.get(str(request.url), "<html></html>"))

    return httpx.MockTransport(handler)


class Inbox:
    def __init__(self):
        self.messages = []

    async def __call__(self, text, buttons):
        self.messages.append((text, buttons))


# ---------------------------------------------------------------- Parser


def test_parse_content_rewards_unescapes_dollar():
    page = cr_page(cr_campaign("a1", "$$5,000 Marlon Clipping Campaign", "Get paid to clip Marlon"))
    [c] = content_rewards.parse(page)
    assert c.title == "$5,000 Marlon Clipping Campaign" and c.rate_per_1k_usd == 1.5 and c.budget_left_usd == 900
    assert c.url == "https://contentrewards.com/c/campaigns/a1"


def test_parse_clyper_groups_and_names():
    page = clyper_page(now=["kai-cenat"], ended=["adin-ross"], names={"kai-cenat": "Kai Cenat"})
    got = {c.external_id: c for c in clyper.parse(page)}
    assert got["kai-cenat"].state == "now" and got["kai-cenat"].title == "Kai Cenat"
    assert got["adin-ross"].state == "ended"


def test_parse_vyro_initial_page():
    camp = {"id": "x1", "slug": "gta-6-launch-ab12", "name": "GTA 6 Launch Clips", "visibility": "public",
            "workspace": {"name": "Rockstar Fans"}, "payoutModel": {"model": "CPM", "payRate": 2.5},
            "budget": {"value": 10000, "spent": 4000, "remaining": 6000}, "status": {"id": "active"},
            "targeting": {"languages": ["en"], "platforms": ["tiktok", "youtube"]},
            "requirements": {"text": {"ftcDisclosureHashtags": ["#ad"]}}}
    hidden = dict(camp, slug="intern", visibility="private")
    page = flight_page('6:["$","$L4b",null,{"initialPage":{"data":' + json.dumps([camp, hidden]) + '}}]\n')
    [c] = vyro.parse(page)
    assert c.url == "https://vyro.com/campaigns/gta-6-launch-ab12" and c.brand == "Rockstar Fans"
    assert c.rate_per_1k_usd == 2.5 and c.budget_left_usd == 6000 and c.platforms == ["tiktok", "youtube"]
    assert c.raw["disclosure"] == ["#ad"]


def test_parse_ssemble_own_and_mirrored():
    own = {"source": "ssemble", "externalId": "ssemble-1", "status": "active", "title": "Bobby GTA VI Clipping | $$1 CPM",
           "creatorName": "Bobby", "pricePerViewCents": 100, "totalBudgetCents": 10000, "budgetSpentCents": 705,
           "socialPlatforms": ["tiktok", "youtube"]}
    mirror = {"source": "whop", "externalId": "a5c6", "status": "active", "title": "$$12,500 LACY GTA VI Marathon Pool",
              "brand": "Reach", "campaignType": "pool", "totalBudgetCents": 1250000, "budgetSpentCents": 0}
    page = flight_page('7:["$","$L24",null,{"liveCampaigns":' + json.dumps([own, mirror, dict(own, status="ended", externalId="x")]) + '}]\n')
    got = {c.external_id: c for c in ssemble.parse(page)}
    assert set(got) == {"ssemble-1", "a5c6"}
    assert got["ssemble-1"].rate_per_1k_usd == 1.0 and got["ssemble-1"].budget_left_usd == 92.95
    assert got["a5c6"].source == "content_rewards" and got["a5c6"].pool_usd == 12500 and "/c/campaigns/a5c6" in got["a5c6"].url


def test_content_rewards_detail_and_group():
    payload = ('5:{"description":"Get paid to clip YourRAGE","feeSchedule":"standard","id":"be9b","group":{"campaignIds":'
               '["a5c6aaaa-cd53-4b81-9305-4a2d1696872a","be9b123e-ea47-4305-b6c5-af81f503b247"]},'
               '"name":"YourRAGE $$5,000 GTA 6 Pool Campaign","organization":{},"type":"pool"}\n')
    listing, related = content_rewards.parse_detail(flight_page(payload), "be9b123e-ea47-4305-b6c5-af81f503b247")
    assert listing.title == "YourRAGE $5,000 GTA 6 Pool Campaign" and listing.pay_model == "pool"
    assert listing.description == "Get paid to clip YourRAGE" and len(related) == 2


def test_keyword_matching_word_boundaries():
    l = content_rewards.Listing
    assert monitor.match_reason(l(source="x", external_id="1", title="GTA 6 Clipping", url=""), {})
    assert monitor.match_reason(l(source="x", external_id="1", title="Grand Theft Auto VI launch", url=""), {})
    assert monitor.match_reason(l(source="x", external_id="1", title="gtag analytics", url=""), {}) is None


def test_streamer_matching_two_words(conn):
    registry.add_streamer(conn, "twitch", "kaicenat", "Kai Cenat", status="watch")
    names = monitor.streamer_names(conn)
    l = content_rewards.Listing(source="x", external_id="1", title="$10K Kai Cenat Pool", url="")
    assert "Kai Cenat" in monitor.match_reason(l, names)


# ---------------------------------------------------------------- Ende-zu-Ende


async def test_new_campaign_alert_then_confirm_allows(conn):
    sid = registry.add_streamer(conn, "twitch", "kaicenat", "Kai Cenat", status="watch")
    pages = {
        content_rewards.URL: cr_page(
            cr_campaign("c-gta", "Kai Cenat GTA 6 Marathon Clipping", "Clip the GTA VI marathon"),
            cr_campaign("c-other", "Shoe brand launch"),
        ),
        clyper.URL: clyper_page(),
    }
    inbox = Inbox()
    with http_client(transport(pages)) as client:
        stats = await monitor.poll(conn, inbox, client)
    assert stats["new"] == 2 and stats["alerts"] == 1
    text, buttons = inbox.messages[0]
    assert "Kai Cenat GTA 6" in text and "Stichwort" in text
    cid = conn.execute("SELECT id FROM campaigns WHERE external_id = 'c-gta'").fetchone()[0]
    assert buttons == [("Beigetreten", f"join:camp:{cid}"), ("Ignorieren", f"ignore:camp:{cid}")]

    # zweiter Zyklus: keine doppelte Meldung
    with http_client(transport(pages)) as client:
        await monitor.poll(conn, inbox, client)
    assert len(inbox.messages) == 1

    # Andy tritt bei, trägt Regeln ein, bestätigt
    assert "beigetreten" in handle_callback(conn, f"join:camp:{cid}")
    rec = datetime(2026, 11, 19, 8, tzinfo=UTC)
    now = datetime(2026, 11, 19, 9, tzinfo=UTC)
    args = dict(source_platform="twitch", target_platform="tiktok", language="en",
                recorded_at=rec, ingest_mode="recorder", allow_recorder=True, now=now)
    pid = registry.add_permission(
        conn, sid, "campaign", ["tiktok"], ["en"], ["recorder"], evidence_url="https://contentrewards.com/campaigns",
        campaign_id=cid, valid_from=datetime(2026, 11, 18, tzinfo=UTC),
        footage_from=datetime(2026, 11, 19, tzinfo=UTC),
    )
    assert not registry.check(conn, sid, **args).allowed  # Entwurf
    registry.confirm(conn, pid)
    d = registry.check(conn, sid, **args)
    assert d.allowed and d.rules.disclosure_required
    assert not registry.check(conn, sid, **{**args, "recorded_at": datetime(2026, 11, 18, tzinfo=UTC)}).allowed


async def test_exhausted_campaign_stops_posting(conn):
    sid = registry.add_streamer(conn, "twitch", "lacy", "Lacy", status="watch")
    inbox = Inbox()
    pages = {content_rewards.URL: cr_page(cr_campaign("c1", "Lacy GTA 6 Clipping")), clyper.URL: clyper_page()}
    with http_client(transport(pages)) as client:
        await monitor.poll(conn, inbox, client)
    cid = conn.execute("SELECT id FROM campaigns").fetchone()[0]
    pid = registry.add_permission(conn, sid, "campaign", ["tiktok"], ["en"], ["official"],
                                  evidence_url="x", campaign_id=cid, valid_from=datetime(2026, 11, 1, tzinfo=UTC))
    registry.confirm(conn, pid)
    pages[content_rewards.URL] = cr_page(cr_campaign("c1", "Lacy GTA 6 Clipping", budget_left=0, progress=100))
    with http_client(transport(pages)) as client:
        stats = await monitor.poll(conn, inbox, client)
    assert stats["exhausted"] == 1 and "erschöpft" in inbox.messages[-1][0]
    d = registry.check(conn, sid, "twitch", "tiktok", "en", datetime(2026, 11, 19, tzinfo=UTC), "official",
                       now=datetime(2026, 11, 20, tzinfo=UTC))
    assert not d.allowed


async def test_clyper_baseline_then_change_alert(conn):
    registry.add_streamer(conn, "twitch", "kaicenat", "Kai Cenat", status="watch")
    registry.add_streamer(conn, "kick", "n3on", "N3on", status="watch")
    inbox = Inbox()
    names = {"kai-cenat": "Kai Cenat", "n3on": "N3on"}
    pages = {content_rewards.URL: cr_page(), clyper.URL: clyper_page(now=["kai-cenat"], ended=["n3on"], names=names)}
    with http_client(transport(pages)) as client:
        await monitor.poll(conn, inbox, client)
    assert len(inbox.messages) == 1 and "Kai Cenat" in inbox.messages[0][0] and inbox.messages[0][1] == []
    pages[clyper.URL] = clyper_page(now=["kai-cenat", "n3on"], names=names)
    with http_client(transport(pages)) as client:
        await monitor.poll(conn, inbox, client)
    assert len(inbox.messages) == 2 and "N3on" in inbox.messages[1][0] and inbox.messages[1][1]


async def test_one_broken_source_does_not_stop_others(conn):
    def handler(request):
        if "clyper" in str(request.url):
            return httpx.Response(503)
        return httpx.Response(200, text=cr_page(cr_campaign("x", "GTA VI clips")))

    inbox = Inbox()
    with http_client(httpx.MockTransport(handler)) as client:
        stats = await monitor.poll(conn, inbox, client)
    assert stats["alerts"] == 1
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'campaign.source_error'").fetchone()[0] == 1


def test_ignore_button(conn):
    cid = conn.execute("INSERT INTO campaigns (source, external_id, title, status) VALUES ('x','1','t','seen')").lastrowid
    assert "ignoriert" in handle_callback(conn, f"ignore:camp:{cid}")
    assert conn.execute("SELECT status FROM campaigns WHERE id = ?", (cid,)).fetchone()[0] == "rejected"


async def test_handler_reschedules_first(conn):
    inbox = Inbox()

    async def failing_poll(*a, **k):
        raise RuntimeError("Netz weg")

    import clips.campaigns.monitor as m

    orig = m.poll
    m.poll = failing_poll
    try:
        handler = monitor.make_handler(conn, inbox)
        try:
            await handler({})
        except RuntimeError:
            pass
    finally:
        m.poll = orig
    assert conn.execute("SELECT COUNT(*) FROM jobs WHERE kind = ? AND status = 'pending'",
                        (monitor.JOB_KIND,)).fetchone()[0] == 1
    assert jobs.ensure_scheduled(conn, monitor.JOB_KIND) is None


def test_alert_text_unknown_state_and_watch(conn):
    conn.execute("INSERT INTO streamers (display_name, login, platform) VALUES ('IShowSpeed', 'ishowspeed', 'youtube')")
    l = content_rewards.Listing(source="vyro", external_id="s1", title="IShowSpeed Live Clipping", url="u", state="active")
    reason = monitor.match_reason(l, monitor.streamer_names(conn))
    row, _ = monitor.upsert(conn, l, reason)
    text = monitor.alert_text(row, l)
    assert text.startswith("🚨 Neue IShowSpeed-Kampagne") and "Programm läuft" in text
