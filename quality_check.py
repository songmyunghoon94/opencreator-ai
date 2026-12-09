"""Inspect MP4 structure, full decoding, black frames, silence and loudness."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

from main import SIZES
from subtitles import read_srt
from sync_check import audio_duration, inspect_sync, read_words


def run_ffmpeg(args):
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("FFmpeg is required on PATH.")
    return subprocess.run([exe, "-hide_banner", "-nostdin", *args],
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace")


def probe(path):
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe is required on PATH.")
    return json.loads(subprocess.check_output(
        [exe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        text=True))


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def intervals(log, kind, duration=None):
    results = []
    if kind == "black":
        for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", log):
            start, end, length = map(float, m.groups())
            results.append({"start": start, "end": end, "seconds": length})
    else:
        start = None
        for m in re.finditer(r"silence_(start|end):\s*(-?[\d.]+)", log):
            value = float(m.group(2))
            if m.group(1) == "start":
                start = max(0.0, value)
            elif start is not None:
                results.append({"start": start, "end": value, "seconds": round(value - start, 6)})
                start = None
        if start is not None and duration is not None and duration >= start:
            results.append({"start": start, "end": duration, "seconds": round(duration - start, 6)})
    return results


def loudness(log):
    # loudnorm prints one JSON block at the end of a complete measurement.
    for block in reversed(re.findall(r"\{[^{}]*\}", log, re.S)):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if "input_i" in data and "input_tp" in data:
            return {"integrated_lufs": number(data["input_i"]),
                    "true_peak_dbtp": number(data["input_tp"]),
                    "loudness_range_lu": number(data.get("input_lra"))}
    raise ValueError("FFmpeg loudness measurement unavailable.")


def inspect_video(path, *, preset=None, narration=None, subtitles=None, word_times=None,
                  black_seconds=0.5, silence_seconds=2.0, silence_db=-45.0,
                  target_lufs=-21.0, loudness_tolerance=3.0, max_peak=-1.0):
    if not all(math.isfinite(x) for x in (black_seconds, silence_seconds, silence_db,
                                         target_lufs, loudness_tolerance, max_peak)):
        raise ValueError("Thresholds must be finite.")
    if not (black_seconds > 0 and silence_seconds > 0 and -100 <= silence_db <= 0
            and -70 <= target_lufs <= 0 and loudness_tolerance >= 0 and -20 <= max_peak <= 0):
        raise ValueError("Invalid quality thresholds.")
    if preset is not None and preset not in SIZES:
        raise ValueError("Unknown preset.")
    if word_times is not None and subtitles is None:
        raise ValueError("Word times require subtitles.")
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError("Video file not found.")
    data = probe(path)
    errors, warnings = [], []
    report = {"file": str(path), "errors": errors, "warnings": warnings,
              "black_intervals": [], "silence_intervals": [],
              "visual_and_acoustic_review_required": True}
    vs = [s for s in data.get("streams", []) if s.get("codec_type") == "video"
          and not s.get("disposition", {}).get("attached_pic")]
    aus = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if len(vs) != 1 or len(aus) != 1:
        errors.append("Expected exactly one video and one audio stream.")
        report["status"] = "FAIL"
        return report
    v, a = vs[0], aus[0]
    vd, ad = number(v.get("duration")), number(a.get("duration"))
    try:
        fps = float(Fraction(v["avg_frame_rate"]))
    except (KeyError, ValueError, ZeroDivisionError):
        fps = None
    report["metadata"] = {"width": v.get("width"), "height": v.get("height"),
                          "fps": fps, "video_codec": v.get("codec_name"),
                          "audio_codec": a.get("codec_name"), "video_seconds": vd,
                          "audio_seconds": ad}
    if preset and (v.get("width"), v.get("height")) != SIZES[preset]:
        errors.append("Resolution does not match preset.")
    if fps != 25:
        errors.append("Expected 25 fps.")
    if v.get("codec_name") != "h264" or a.get("codec_name") != "aac":
        errors.append("Expected H.264 video and AAC audio.")
    if vd is None or ad is None or min(vd, ad) <= 0:
        errors.append("Stream duration is missing or invalid.")
    elif abs(vd - ad) > .12:
        errors.append("Audio/video duration difference exceeds 120 ms.")
    if narration is not None:
        expected = audio_duration(narration)
        report["narration_seconds"] = expected
        if ad is None or abs(ad - expected) > .12 or vd is None or abs(vd - expected) > .12:
            errors.append("Output duration differs from narration by over 120 ms.")
    # Decode both streams completely; do not infer integrity from metadata alone.
    decoded = run_ffmpeg(["-v", "error", "-xerror", "-i", str(path),
                          "-map", f"0:{v['index']}", "-map", f"0:{a['index']}",
                          "-f", "null", "-"])
    report["decode_ok"] = decoded.returncode == 0
    if decoded.returncode:
        errors.append("Full stream decoding failed.")
        report["decode_error"] = decoded.stderr[-2000:]
    else:
        scan = run_ffmpeg(["-v", "info", "-i", str(path), "-map", f"0:{v['index']}",
                           "-map", f"0:{a['index']}",
                           "-vf", f"blackdetect=d={black_seconds}:pix_th=0.10:pic_th=0.98",
                           "-af", f"silencedetect=n={silence_db}dB:d={silence_seconds},loudnorm=I=-21:TP=-1:LRA=7:print_format=json",
                           "-f", "null", "-"])
        if scan.returncode:
            errors.append("Black/silence/loudness analysis failed.")
            report["analysis_error"] = scan.stderr[-2000:]
        else:
            report["black_intervals"] = intervals(scan.stderr, "black", vd)
            report["silence_intervals"] = intervals(scan.stderr, "silence", ad)
            if report["black_intervals"]:
                warnings.append("Black-screen intervals detected; review intentional fades.")
            if report["silence_intervals"]:
                warnings.append("Silence intervals detected; review intended pauses.")
            try:
                report["loudness"] = loudness(scan.stderr)
                measured = report["loudness"]
                if measured["integrated_lufs"] is None:
                    warnings.append("Integrated loudness is unavailable or below the measurement gate.")
                elif abs(measured["integrated_lufs"] - target_lufs) > loudness_tolerance:
                    warnings.append("Integrated loudness is outside the target range.")
                if measured["true_peak_dbtp"] is not None and measured["true_peak_dbtp"] > max_peak:
                    warnings.append("True peak exceeds the target ceiling.")
            except ValueError as exc:
                errors.append(str(exc))
    if subtitles is not None:
        try:
            check = inspect_sync(read_srt(subtitles), ad or 0,
                                 read_words(word_times) if word_times else None)
            report["subtitle_check"] = check
            if check["status"] == "FAIL":
                errors.append("Subtitle timing check failed.")
            elif check["status"] == "TIMING_ONLY_UNVERIFIED":
                warnings.append("Subtitle acoustic sync not verified (no word times).")
        except (OSError, ValueError) as exc:
            errors.append(f"Subtitle check: {exc}")
    report["status"] = "FAIL" if errors else "REVIEW" if warnings else "PASS_TECHNICAL"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True)
    parser.add_argument("--preset", choices=SIZES)
    parser.add_argument("--narration")
    parser.add_argument("--subtitles")
    parser.add_argument("--word-times")
    parser.add_argument("--black-seconds", type=float, default=.5)
    parser.add_argument("--silence-seconds", type=float, default=2)
    parser.add_argument("--silence-db", type=float, default=-45)
    parser.add_argument("--target-lufs", type=float, default=-21)
    parser.add_argument("--loudness-tolerance", type=float, default=3)
    parser.add_argument("--max-peak", type=float, default=-1)
    args = parser.parse_args()
    try:
        result = inspect_video(args.video, preset=args.preset, narration=args.narration,
                               subtitles=args.subtitles, word_times=args.word_times,
                               black_seconds=args.black_seconds, silence_seconds=args.silence_seconds,
                               silence_db=args.silence_db, target_lufs=args.target_lufs,
                               loudness_tolerance=args.loudness_tolerance, max_peak=args.max_peak)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return {"PASS_TECHNICAL": 0, "FAIL": 1, "REVIEW": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
