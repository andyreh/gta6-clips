"""Laufenden YouTube-Livestream einer Kampagne in 15-Minuten-Stücken in den Kampagnen-Eingang schreiben.

Nur für Kampagnen in `ingest.youtube_campaign_exceptions` (Andys ausdrückliche Ausnahme von „kein YouTube-Download“,
CLAUDE.md) und nur solange die Kampagne aktiv ist. Jedes fertige Stück landet als .ts in data/inbox/kampagne-<id>/;
dort übernimmt der normale Eingang (Lautheit, Transkript-Scan, Redaktion, Gate, Freigabe).

    uv run python scripts/youtube_live.py 124 https://www.youtube.com/watch?v=<id> [--minutes 15]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from clips.core.config import ROOT, load_config, load_env
from clips.core.db import open_db

STREAMLINK = ROOT / ".venv" / "bin" / "streamlink"


def allowed(campaign_id: int) -> tuple[bool, str]:
    cfg = load_config()
    if not cfg.ingest.youtube_all_campaigns and campaign_id not in cfg.ingest.youtube_campaign_exceptions:
        return False, "Kampagne nicht in ingest.youtube_campaign_exceptions"
    conn = open_db(cfg.db_path)
    row = conn.execute("SELECT status FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if row is None or row["status"] != "active":
        return False, f"Kampagne nicht aktiv ({row['status'] if row else 'fehlt'})"
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("campaign_id", type=int)
    ap.add_argument("url")
    ap.add_argument("--minutes", type=int, default=15)
    ap.add_argument("--quality", default="1080p60,1080p,720p60,best")
    args = ap.parse_args()
    load_env()
    cfg = load_config()
    inbox = cfg.data_path / "inbox" / f"kampagne-{args.campaign_id}"
    work = cfg.data_path / "work" / f"live-{args.campaign_id}"
    inbox.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    misses = 0
    while misses < 3:
        ok, why = allowed(args.campaign_id)  # vor jedem Stück neu prüfen (fail-closed)
        if not ok:
            print(f"Stopp: {why}", flush=True)
            return 1
        part = work / f"live-{datetime.now():%Y%m%d-%H%M%S}.ts"
        cmd = [str(STREAMLINK), "--stream-segmented-duration", f"00:{args.minutes:02d}:00", "-f", "-o", str(part),
               args.url, args.quality]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        if part.exists() and part.stat().st_size > 5_000_000:
            part.rename(inbox / part.name)  # fertig → Eingang (dort wartet der Scan, bis die Datei ruht)
            print(f"Stück fertig: {part.name}", flush=True)
            misses = 0
        else:
            part.unlink(missing_ok=True)
            misses += 1
            print(f"Kein Stream ({misses}/3), neuer Versuch in 60 s", flush=True)
            time.sleep(60)
    print("Stream beendet.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
