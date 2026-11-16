"""ASS-Untertitel: Hook, Kontextzeile, Werbekennzeichnung, Quellenangabe und Wort-für-Wort-Captions.

Sicherheitszonen (1080×1920): kein Text in den oberen 12 %, unteren 22 % und rechten 12 %.
"""

from __future__ import annotations

from dataclasses import dataclass

W, H = 1080, 1920
TOP_SAFE = int(H * 0.12)
BOTTOM_SAFE = int(H * 0.22)
RIGHT_SAFE = int(W * 0.12)
SIDE = 70


@dataclass(frozen=True)
class CaptionStyle:
    name: str
    font: str
    size: int
    primary: str  # ASS-Farbe &HBBGGRR&
    active: str
    outline: int
    upper: bool


STYLES = {
    "a": CaptionStyle("a", "Arial Black", 78, "&HFFFFFF&", "&H00E0FF&", 6, False),
    "b": CaptionStyle("b", "Impact", 92, "&HFFFFFF&", "&H6EFF3C&", 5, True),
    "c": CaptionStyle("c", "Avenir Next", 80, "&HFFFFFF&", "&HC86BFF&", 6, False),
}


def ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def chunks(words: list[dict], max_words: int = 3, max_gap: float = 0.6) -> list[list[dict]]:
    """2–3 Wörter je Zeile; neue Zeile bei Pause oder Satzzeichen."""
    out: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur and (len(cur) >= max_words or w["s"] - cur[-1]["e"] > max_gap or cur[-1]["w"][-1:] in ".!?,"):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def build_ass(
    *,
    duration: float,
    hook: str,
    credit: str,
    style: str = "a",
    words: list[dict] | None = None,
    context_line: str | None = None,
    ad_label: str | None = None,
    hook_position: str = "top",
) -> str:
    st = STYLES[style]
    hook_y = int(H * 0.16) if hook_position == "top" else int(H * 0.40)
    caption_margin_v = int(H * 0.30)  # Unterkante der Captions bei 70 % Höhe
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Hook,{st.font},86,&HFFFFFF&,&HFFFFFF&,&H000000&,&H80000000&,1,0,0,0,100,100,0,0,1,7,2,8,"
        f"{SIDE},{SIDE + RIGHT_SAFE},{hook_y},1",
        f"Style: Context,{st.font},48,&HFFFFFF&,&HFFFFFF&,&H000000&,&H80000000&,1,0,0,0,100,100,0,0,1,4,1,8,"
        f"{SIDE},{SIDE + RIGHT_SAFE},{hook_y + 230},1",
        f"Style: Caption,{st.font},{st.size},{st.primary},&HFFFFFF&,&H000000&,&H80000000&,1,0,0,0,100,100,0,0,1,"
        f"{st.outline},2,2,{SIDE},{SIDE + RIGHT_SAFE},{caption_margin_v},1",
        f"Style: Credit,Arial Black,40,&HFFFFFF&,&HFFFFFF&,&H000000&,&H80000000&,1,0,0,0,100,100,0,0,1,3,1,1,"
        f"{SIDE},{RIGHT_SAFE},{BOTTOM_SAFE + 30},1",
        f"Style: Ad,Arial Black,54,&H000000&,&HFFFFFF&,&HFFFFFF&,&HFFFFFF&,1,0,0,0,100,100,0,0,3,10,0,7,"
        f"{SIDE},{RIGHT_SAFE},{TOP_SAFE + 10},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    hook_end = min(2.5, duration)
    lines.append(f"Dialogue: 2,{ts(0)},{ts(hook_end)},Hook,,0,0,0,,{{\\fad(0,200)}}{esc(hook)}")
    if context_line:
        lines.append(f"Dialogue: 2,{ts(0.3)},{ts(min(4.0, duration))},Context,,0,0,0,,{esc(context_line)}")
    if ad_label:
        lines.append(f"Dialogue: 3,{ts(0)},{ts(min(3.0, duration))},Ad,,0,0,0,,{esc(ad_label)}")
    lines.append(f"Dialogue: 1,{ts(0)},{ts(duration)},Credit,,0,0,0,,{esc(credit)}")
    for group in chunks(words or []):
        for i, w in enumerate(group):
            start = w["s"]
            end = group[i + 1]["s"] if i + 1 < len(group) else max(w["e"], w["s"] + 0.25)
            if start >= duration:
                break
            parts = []
            for j, g in enumerate(group):
                word = esc(g["w"].upper() if st.upper else g["w"])
                parts.append(f"{{\\c{st.active}}}{word}{{\\c{st.primary}}}" if j == i else word)
            lines.append(f"Dialogue: 0,{ts(start)},{ts(min(end, duration))},Caption,,0,0,0,,{' '.join(parts)}")
    return "\n".join(lines) + "\n"


def words_in_clip(transcript: dict | None, start: float, end: float) -> list[dict]:
    """Wörter des Kandidaten-Transkripts auf die Clip-Zeit umrechnen."""
    if not transcript:
        return []
    return [{"w": w["w"], "s": round(w["s"] - start, 2), "e": round(w["e"] - start, 2)}
            for w in transcript.get("words", []) if w["s"] >= start and w["e"] <= end and w["w"]]
