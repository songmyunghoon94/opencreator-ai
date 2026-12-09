"""Build one-line SRT cues from WhisperX word timestamps (no fabricated times)."""
from dataclasses import dataclass
import math
import csv
from pathlib import Path

from subtitles import Cue, estimated_width
from sync_check import normalized


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


def extract_words(result):
    words = []
    for i, item in enumerate(result.get("word_segments", []), 1):
        text = " ".join(str(item.get("word") or "").split())
        if not text:
            continue
        if not normalized(text):
            if words:
                prev = words[-1]
                words[-1] = Word(prev.text + text, prev.start, prev.end)
            continue
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Word {i} ({text!r}) lacks alignment; review audio/model.") from exc
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError(f"Invalid time for word {i}")
        start, end = round(start, 3), round(end, 3)
        if end <= start or (words and start < words[-1].end):
            raise ValueError(f"Word {i}: zero length, overlap or out-of-order timing")
        if any(c in text for c in "{}\\"):
            raise ValueError(f"Word {i}: unsupported subtitle control character")
        words.append(Word(text, start, end))
    if not words:
        raise ValueError("No usable aligned words.")
    return words


def group_words(words, width=1080, size=70, outline=3, max_duration=3.5, gap=0.45):
    if not all(math.isfinite(x) for x in (width, size, outline, max_duration, gap)):
        raise ValueError("Settings must be finite.")
    if not (width > 0 and 8 <= size <= 200 and 0 <= outline <= 20
            and max_duration > 0 and gap >= 0):
        raise ValueError("Invalid caption settings.")
    cues, group = [], []

    def fits(text):
        return estimated_width(text, size) + 2 * outline <= width * 0.9

    def flush():
        if group:
            cues.append(Cue(group[0].start, group[-1].end,
                            " ".join(w.text for w in group)))
            group.clear()

    for word in words:
        if not fits(word.text):
            raise ValueError(f"Word too wide for one line: {word.text!r}")
        if group:
            combined = " ".join([w.text for w in group] + [word.text])
            if (not fits(combined) or word.end - group[0].start > max_duration
                    or word.start - group[-1].end >= gap
                    or group[-1].text.endswith((".", "!", "?", "。", "！", "？"))):
                flush()
        group.append(word)
    flush()
    return cues


def stamp(value):
    h, rest = divmod(round(value * 1000), 3600000)
    m, rest = divmod(rest, 60000)
    s, ms = divmod(rest, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def save_captions(words, cues, folder):
    folder = Path(folder)
    with (folder / "word_times.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["word", "start", "end"])
        writer.writerows((w.text, f"{w.start:.3f}", f"{w.end:.3f}") for w in words)
    with (folder / "captions.srt").open("x", encoding="utf-8") as f:
        for i, cue in enumerate(cues, 1):
            f.write(f"{i}\n{stamp(cue.start)} --> {stamp(cue.end)}\n{cue.text}\n\n")
