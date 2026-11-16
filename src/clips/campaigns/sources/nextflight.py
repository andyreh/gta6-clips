"""Liest die eingebetteten Daten öffentlicher Next.js-Seiten (`self.__next_f.push`)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)
_DECODER = json.JSONDecoder()


def flight_text(html: str) -> str:
    return "".join(json.loads(f'"{c}"') for c in _CHUNK.findall(html))


def iter_objects(text: str, marker: str) -> Iterator[Any]:
    """Liefert jedes JSON-Objekt bzw. jede Liste, die an `marker` beginnt.

    `marker` muss mit `{` oder `[` enden, z. B. '{"campaign":{' oder '"groups":['.
    """
    # Marker wie '"groups":[' werden ab der letzten (öffnenden) Klammer dekodiert
    skip = 0 if marker.startswith(("{", "[")) else len(marker) - 1
    pos = 0
    while (i := text.find(marker, pos)) != -1:
        start = i + skip
        try:
            obj, end = _DECODER.raw_decode(text, start)
        except ValueError:
            pos = i + len(marker)
            continue
        yield obj
        pos = end


def unescape_dollar(value: Any) -> Any:
    """React-Flight schreibt ein wörtliches '$' als '$$'."""
    if isinstance(value, str):
        return value.replace("$$", "$")
    return value
