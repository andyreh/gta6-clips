"""Titel, Beschreibung und Hashtags je Plattform und Sprache (R3: „Werbung |“/„Ad |“ am Anfang bei bezahlten Clips)."""

from __future__ import annotations

from clips.rights.rules import Rules


def hashtags(chief: dict, rules: Rules) -> list[str]:
    tags: list[str] = []
    for t in list(rules.required_hashtags) + list(chief.get("hashtags", [])):
        t = "#" + t.strip().lstrip("#")
        if len(t) > 1 and t.lower() not in {x.lower() for x in tags}:
            tags.append(t)
    required = len(rules.required_hashtags)
    return tags[: max(5, required)]


def description(chief: dict, rules: Rules, lang: str, streamer_handle: str, platform_name: str) -> str:
    base = (chief.get(f"beschreibung_{lang}") or "").strip()
    source = f"Clip: {streamer_handle} ({platform_name})"
    if source.lower() not in base.lower():
        base = f"{base}\n{source}".strip()
    if rules.required_description and rules.required_description not in base:
        base = f"{base}\n{rules.required_description}"
    if rules.disclosure_required:
        prefix = "Werbung | " if lang == "de" else "Ad | "
        if not base.startswith(prefix):
            base = prefix + base
    return base


def title(chief: dict, lang: str, rules: Rules, limit: int = 90) -> str:
    t = (chief.get(f"titel_{lang}") or chief.get("hook_text") or "").strip()
    if rules.disclosure_required:
        t = ("Werbung | " if lang == "de" else "Ad | ") + t
    return t[:limit]


def caption(desc: str, tags: list[str], limit: int = 2200) -> str:
    return f"{desc}\n\n{' '.join(tags)}"[:limit]
