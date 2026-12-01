"""Schreibt die Code-Dokumentation ins Second Brain (Andy, 01.12.): `uv run python scripts/second_brain_doc.py`.

Erzeugt `03 Projects/GTA 6 Clips/Code-Dokumentation.md` komplett neu aus dem Code: Aufbau, jedes Modul mit Zweck und
Funktionen, Konfiguration, Tests und Verlauf aller Commits. Nach jedem Meilenstein neu ausführen.
"""

from __future__ import annotations

import ast
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAULT = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/Second Brain"
OUT = VAULT / "03 Projects/GTA 6 Clips/Code-Dokumentation.md"
REPO = "https://github.com/andyreh/gta6-clips"

AREAS = {
    "core": "Grundgerüst: Datenbank, Jobs, Konfiguration, Kosten, Telegram, Status",
    "discovery": "Wer streamt gerade GTA 6, wen dürfen wir clippen, wen fragen wir an",
    "campaigns": "Clipping-Kampagnen finden, Regeln auslesen, Erlaubnis-Entwürfe",
    "rights": "Rechte-Register, fail-closed: ohne bestätigte Erlaubnis nichts",
    "ingest": "Material besorgen: Mitschnitt, offizielle Wege, VODs, Eingangsordner, Speicher",
    "signals": "Highlights erkennen: Chat, Lautstärke, Zuschauer-Clips, Transkript → Kandidaten",
    "editor": "Redaktion mit Claude: Vorfilter, Bildprüfung, Chefredakteur",
    "render": "9:16-Clip schneiden: Layout, Untertitel, Lautheit",
    "gate": "Compliance-Prüfung vor jedem Post",
    "publish": "Posten über Zernio, Takt, Kommentare, Einreichungen",
    "carousel": "Bild-Karussells für Instagram und TikTok",
    "radar": "Themenradar: Post-Ideen aus Twitch-Daten",
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def module_info(path: Path) -> tuple[str, list[str], int]:
    src = path.read_text()
    tree = ast.parse(src)
    doc = " ".join((ast.get_docstring(tree) or "").split("\n\n")[0].split())
    funcs = [f"`{n.name}`" for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
             and not n.name.startswith("_")]
    return doc, funcs, len(src.splitlines())


def modules_section() -> list[str]:
    out = []
    files = sorted(p for p in (ROOT / "src/clips").rglob("*.py") if p.name != "__init__.py")
    groups: dict[str, list[Path]] = {}
    for p in files:
        rel = p.relative_to(ROOT / "src/clips")
        groups.setdefault(rel.parts[0] if len(rel.parts) > 1 else "(Einstieg)", []).append(p)
    for g in ["(Einstieg)", *AREAS]:
        if g not in groups:
            continue
        out.append(f"### {g}" + (f" – {AREAS[g]}" if g in AREAS else " – Start und Kommandozeile"))
        out.append("| Datei | Zweck | Zeilen | Funktionen/Klassen |")
        out.append("|---|---|---|---|")
        for p in groups[g]:
            doc, funcs, n = module_info(p)
            rel = p.relative_to(ROOT)
            fl = ", ".join(funcs[:8]) + (" …" if len(funcs) > 8 else "")
            out.append(f"| [{rel.name}]({REPO}/blob/main/{rel}) | {doc.replace('|', '/')} | {n} | {fl} |")
        out.append("")
    return out


def main() -> None:
    py = [p for p in (ROOT / "src").rglob("*.py")]
    tests = list((ROOT / "tests").glob("test_*.py"))
    n_tests = sum(len(re.findall(r"^(?:async )?def test_", t.read_text(), re.M)) for t in tests)
    loc = sum(len(p.read_text().splitlines()) for p in py)
    log = git("log", "--reverse", "--date=short", "--pretty=format:- %ad · %s").strip().splitlines()
    head = git("rev-parse", "--short", "HEAD").strip()
    lines = [
        "---",
        "type: project-note",
        "title: Code-Dokumentation",
        'project: "[[GTA 6 Clips]]"',
        "summary: Aufbau und alle Module der GTA-6-Clip-Pipeline, automatisch aus dem Code erzeugt, mit Link zum "
        "GitHub-Repo und dem Verlauf aller Commits.",
        f"captured: {date.today().isoformat()}",
        "tags:",
        "  - topic/ai/automation",
        "---",
        "# Code-Dokumentation",
        "",
        f"> [!info] Automatisch erzeugt am {date.today():%d.%m.%Y} aus Commit `{head}`",
        "> Nicht von Hand ändern, wird bei jedem Update überschrieben (`scripts/second_brain_doc.py`).",
        f"> Kompletter Code: [{REPO}]({REPO}) (privat) · lokal `~/Developer/gta6-clips`",
        "",
        "## Auf einen Blick",
        f"- **{loc:,} Zeilen Python** in {len(py)} Dateien, **{n_tests} Tests** in {len(tests)} Testdateien "
        "(`uv run pytest`).".replace(",", "."),
        "- Ein Prozess (`./clips run`): Telegram-Bot und Job-Worker in einer asyncio-Schleife, alles in einer "
        "SQLite-Datei `data/clips.db`. Jobs sind persistent, werden wiederholt und laufen in zwei Spuren "
        "(Redaktion getrennt vom Rest).",
        "- Geheimnisse nur in `.env` (nie im Repo), Werte in `config/config.yaml`.",
        "- Claude im Betrieb nur Haiku (Vorfilter, Bildprüfung) und Sonnet (Chefredakteur, Kampagnenregeln, Layout).",
        "",
        "## Ablauf eines Clips",
        "1. **Discovery** findet alle 2 Minuten GTA-6-Streams auf Twitch und Kick und gleicht sie mit dem "
        "Rechte-Register ab.",
        "2. **Ingest** nimmt erlaubte Streams auf (Ringpuffer aus 60-s-Segmenten) oder holt VODs bzw. Kampagnen-Footage.",
        "3. **Signals** messen Chat-Aktivität, Lautstärke und Zuschauer-Clips, fusionieren sie und legen bei Spitzen "
        "Kandidaten an.",
        "4. **Editor**: Haiku-Vorfilter (Transkript) → Haiku-Bildprüfung (ist überhaupt Gameplay zu sehen?) → "
        "Sonnet-Chefredakteur mit sechs Standbildern → Prüfung im Code (Risiken, Länge, Sprachen).",
        "5. **Render** schneidet 1080×1920 mit Facecam-Layout, Hook, Wort-für-Wort-Untertiteln, Werbekennzeichnung, "
        "−14 LUFS.",
        "6. **Gate** prüft fail-closed (Rechte, Spoiler, Musik, Gewalt in den ersten 15 s …), dann Freigabe per "
        "Telegram oder Automatik.",
        "7. **Publish** plant je Konto (EN und DE: TikTok, YouTube, Instagram) über Zernio, holt den Link und erinnert "
        "an die Einreichung bei der Kampagne.",
        "",
        "## Module",
        *modules_section(),
        "## Verlauf (alle Commits)",
        *log,
        "",
        "## Verbindungen",
        "- [[GTA 6 Clips]] – Hauptnotiz mit Stand, Entscheidungen und Log",
        "",
    ]
    OUT.write_text("\n".join(lines))
    print(f"geschrieben: {OUT} ({len(lines)} Zeilen)")


if __name__ == "__main__":
    main()
