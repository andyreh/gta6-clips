# GTA-6-Clip-Pipeline

Clips aus GTA-6-Streams – nur mit dokumentierter Erlaubnis (fail-closed), Freigabe per Telegram.

- Konzept: `01_KONZEPT.md` · Bauanleitung: `02_HANDOFF_CLAUDE_CODE.md`
- Stand: `docs/STATUS.md` · Entscheidungen: `docs/DECISIONS.md`
- Einrichtung (Accounts, Schlüssel): `docs/EINRICHTUNG.md` · Betrieb: `docs/RUNBOOK.md`

```
uv sync            # Abhängigkeiten
uv run pytest      # Tests
uv run clips --help
docker compose up -d --build
```
