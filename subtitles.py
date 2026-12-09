"""Plain-text SRT parsing, one-line ASS styling, and timing validation."""
from dataclasses import dataclass
import math
import re
import unicodedata
from pathlib import Path

TIME = re.compile(r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})")


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def seconds(value):
    m = TIME.fullmatch(value.strip())
    if not m:
        raise ValueError(f"Invalid SRT timestamp: {value}")
    h, minute, s, ms = map(int, m.groups())
    return h * 3600 + minute * 60 + s + ms / 1000


def read_srt(path):
    raw = Path(path).read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError("SRT is empty.")
    cues = []
    for index, block in enumerate(re.split(r"\n[ \t]*\n", raw), 1):
        lines = block.splitlines()
        if len(lines) < 3 or not lines[0].strip().isdigit():
            raise ValueError(f"Malformed SRT block {index}")
        parts = lines[1].split("-->")
        if len(parts) != 2:
            raise ValueError(f"Invalid timing in cue {index}")
        start, end = map(seconds, parts)
        text = " ".join(" ".join(lines[2:]).split())
        if not text or any(c in text for c in "{}\\"):
            raise ValueError(f"Cue {index}: empty text or unsupported ASS control characters")
        if end <= start or (cues and start < cues[-1].end):
            raise ValueError(f"Cue {index}: invalid, overlapping or out-of-order timing")
        cues.append(Cue(start, end, text))
    return cues


def ass_time(value):
    # ASS has centisecond resolution.
    ticks = round(value * 100)
    h, rest = divmod(ticks, 360000)
    minute, rest = divmod(rest, 6000)
    sec, cs = divmod(rest, 100)
    return f"{h}:{minute:02}:{sec:02}.{cs:02}"


def estimated_width(text, size):
    # Conservative heuristic, not a font-metrics or visual guarantee.
    return size * sum(0 if unicodedata.combining(c) else
                      1 if unicodedata.east_asian_width(c) in ("F", "W", "A") else
                      0.35 if c.isspace() else 0.8 for c in text)


def write_ass(cues, path, width, height, size=70, position=60, outline=3,
              font="sans-serif"):
    if not (math.isfinite(size) and 8 <= size <= 200 and
            math.isfinite(position) and 5 <= position <= 95 and
            math.isfinite(outline) and 0 <= outline <= 20):
        raise ValueError("Use font size 8–200, position 5–95%, outline 0–20.")
    if not font.strip() or any(c in font for c in ",\r\n{}\\"):
        raise ValueError("Invalid font family.")
    x, y = round(width / 2), round(height * position / 100)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,{outline},0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for i, cue in enumerate(cues, 1):
        if estimated_width(cue.text, size) + 2 * outline > width * 0.9:
            raise ValueError(f"Cue {i} may exceed one-line safe width; shorten text or reduce font size.")
        if ass_time(cue.start) == ass_time(cue.end):
            raise ValueError(f"Cue {i} is too short for ASS timestamp resolution.")
        events.append(f"Dialogue: 0,{ass_time(cue.start)},{ass_time(cue.end)},Default,,0,0,0,,"
                      + rf"{{\an5\pos({x},{y})\q2}}" + cue.text)
    Path(path).write_text(header + "\n".join(events) + "\n", encoding="utf-8")
