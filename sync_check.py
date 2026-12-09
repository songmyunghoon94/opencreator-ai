"""Compare SRT timing with audio duration and optional word-level alignment CSV."""
import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import unicodedata

from subtitles import read_srt


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold()
                   if c.isalnum())


def audio_duration(audio):
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe is required on PATH.")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=duration:format=duration", "-of", "json", str(audio)
    ], text=True))
    if not info.get("streams"):
        raise ValueError("No audio stream found.")
    for raw in (info["streams"][0].get("duration"), info.get("format", {}).get("duration")):
        try:
            duration = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(duration) and duration > 0:
            return duration
    raise ValueError("Audio duration is unavailable.")


def read_words(path):
    words = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"word", "start", "end"} <= set(reader.fieldnames or []):
            raise ValueError("Word CSV requires word,start,end columns (seconds).")
        for i, row in enumerate(reader, 2):
            try:
                start, end = float(row["start"]), float(row["end"])
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid word time at CSV row {i}") from exc
            word = normalized(row["word"] or "")
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
                raise ValueError(f"Invalid word interval at CSV row {i}")
            if words and start < words[-1][1]:
                raise ValueError(f"Overlapping or out-of-order words at CSV row {i}")
            if word:
                words.append((start, end, word))
    if not words:
        raise ValueError("No aligned words found.")
    return words


def inspect_sync(cues, duration, words=None, tolerance=0.15):
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid audio duration.")
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 2:
        raise ValueError("Tolerance must be between 0 and 2 seconds.")
    issues, results = [], []
    for i, cue in enumerate(cues, 1):
        if cue.end > duration + 0.04:
            issues.append(f"Cue {i}: ends beyond audio duration")
    report = {"audio_duration_seconds": duration, "cue_count": len(cues),
              "tolerance_seconds": tolerance, "issues": issues, "cues": results}
    if words is None:
        report["status"] = "FAIL" if issues else "TIMING_ONLY_UNVERIFIED"
        return report
    if any(end > duration + 0.04 for _, end, _ in words):
        issues.append("Word alignment extends beyond audio duration")
    cursor = 0
    for i, cue in enumerate(cues, 1):
        target = normalized(cue.text)
        first = cursor
        current = ""
        while cursor < len(words) and len(current) < len(target):
            current += words[cursor][2]
            cursor += 1
        if not target or current != target:
            issues.append(f"Cue {i}: text does not match sequential aligned words")
            break
        start_delta = round(cue.start - words[first][0], 6)
        end_delta = round(cue.end - words[cursor - 1][1], 6)
        passed = max(abs(start_delta), abs(end_delta)) <= tolerance + 1e-9
        results.append({"cue": i, "start_delta_seconds": start_delta,
                        "end_delta_seconds": end_delta, "pass": passed})
        if not passed:
            issues.append(f"Cue {i}: boundary error exceeds tolerance")
    if cursor != len(words):
        issues.append("Unmatched aligned words remain")
    report["matched_cues"] = len(results)
    report["status"] = "FAIL" if issues else "PASS_AGAINST_SUPPLIED_ALIGNMENT"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--subtitles", required=True)
    parser.add_argument("--word-times", help="CSV: word,start,end in seconds")
    parser.add_argument("--tolerance-ms", type=float, default=150)
    args = parser.parse_args()
    try:
        cues = read_srt(args.subtitles)
        words = read_words(args.word_times) if args.word_times else None
        report = inspect_sync(cues, audio_duration(args.audio), words,
                              args.tolerance_ms / 1000)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    # 0 = supplied alignment passes; 1 = failure; 3 = alignment unavailable.
    return {"PASS_AGAINST_SUPPLIED_ALIGNMENT": 0, "FAIL": 1,
            "TIMING_ONLY_UNVERIFIED": 3}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
