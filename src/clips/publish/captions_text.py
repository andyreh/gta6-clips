"""Titel, Beschreibung und Hashtags je Plattform und Sprache.

R3: Bezahlte Clips sind immer gekennzeichnet. Wo die Plattform den Hinweis selbst zeigt (TikTok „Inhalte mit
Markenbezug“, Instagram „Bezahlte Partnerschaft“ mit Facebook Login), bleibt der Text sauber (Andy, 18.11.);
sonst „Werbung |“/„Ad |“ am Anfang. Der Hinweis im Bild bleibt in jedem Fall.
"""

from __future__ import annotations

import re

from clips.rights.rules import Rules

# Kennzeichnung setzt nur der Code (je Plattform); falls die Redaktion sie trotzdem schreibt, fliegt sie raus
AD_PREFIX = re.compile(r"^\s*(?:werbung|anzeige|ad)\s*[|:–-]\s*", re.I)


def hashtags(chief: dict, rules: Rules) -> list[str]:
    tags: list[str] = []
    for t in list(rules.required_hashtags) + list(chief.get("hashtags", [])):
        t = "#" + t.strip().lstrip("#")
        if len(t) > 1 and t.lower() not in {x.lower() for x in tags}:
            tags.append(t)
    required = len(rules.required_hashtags)
    return tags[: max(5, required)]


def text_label(rules: Rules, platform_label: bool) -> bool:
    return rules.disclosure_required and not platform_label


def description(chief: dict, rules: Rules, lang: str, streamer_handle: str, platform_name: str,
                platform_label: bool = False) -> str:
    base = AD_PREFIX.sub("", (chief.get(f"beschreibung_{lang}") or "").strip())
    source = f"Clip: {streamer_handle} ({platform_name})"
    if source.lower() not in base.lower():
        base = f"{base}\n{source}".strip()
    if rules.required_description and rules.required_description not in base:
        base = f"{base}\n{rules.required_description}"
    if text_label(rules, platform_label):
        # Andy (18.11.): nicht als erstes Wort, sondern am Ende der ersten Zeile – bleibt in der Vorschau sichtbar
        tag = ad_tag(lang)
        first, _, rest = base.partition("\n")
        if tag.lower() not in first.lower():
            base = f"{first} {tag}" + (f"\n{rest}" if rest else "")
    return base


def ad_tag(lang: str) -> str:
    return "#Werbung" if lang == "de" else "#ad"


VISIBLE_TITLE = 60  # so viel zeigt die Suche/der Feed sicher an; der Hinweis muss darin liegen


def title(chief: dict, lang: str, rules: Rules, limit: int = 90, platform_label: bool = False) -> str:
    t = AD_PREFIX.sub("", (chief.get(f"titel_{lang}") or chief.get("hook_text") or "").strip())
    if text_label(rules, platform_label):
        tag = ad_tag(lang)
        room = min(limit, VISIBLE_TITLE) - len(tag) - 1
        t = f"{t if len(t) <= room else t[:room - 1].rstrip() + '…'} {tag}"
    return t[:limit]


def caption(desc: str, tags: list[str], limit: int = 2200) -> str:
    return f"{desc}\n\n{' '.join(tags)}"[:limit]
