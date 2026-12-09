"""Prepare a narration-length WAV with optional looped background music."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from quality_check import run_ffmpeg, loudness
from sync_check import audio_duration


def measure(path):
    result = run_ffmpeg(["-v", "info", "-i", str(path), "-map", "0:a:0",
                         "-af", "loudnorm=I=-21:TP=-2:LRA=7:print_format=json",
                         "-f", "null", "-"])
    if result.returncode:
        raise RuntimeError("Audio loudness measurement failed: " + result.stderr[-1000:])
    return loudness(result.stderr)


def gain_for(measured, target, max_gain=24):
    current = measured["integrated_lufs"]
    if current is None:
        raise ValueError("Cannot normalize silent or unmeasurable audio.")
    return min(max_gain, target - current)


def mix_audio(narration, output, *, music=None, target_lufs=-21, music_db=-20):
    narration, output = Path(narration).resolve(), Path(output).resolve()
    if not narration.is_file() or output.suffix.lower() != ".wav" or output.exists():
        raise ValueError("Provide existing narration and a new WAV output path.")
    if not (math.isfinite(target_lufs) and -35 <= target_lufs <= -10 and
            math.isfinite(music_db) and -60 <= music_db <= 0):
        raise ValueError("Target must be -35 to -10 LUFS; music offset -60 to 0 dB.")
    duration = audio_duration(narration)
    source = measure(narration)
    gain = gain_for(source, target_lufs)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg required.")
    args = [ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-n", "-i", str(narration)]
    common = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if music is not None:
        music = Path(music).resolve()
        if not music.is_file():
            raise ValueError("Background music file not found.")
        # Music is normalized to a quieter LUFS target, not a fixed raw gain.
        music_gain = gain_for(measure(music), target_lufs + music_db)
        args += ["-stream_loop", "-1", "-i", str(music)]
        filters = (f"[0:a:0]{common},volume={gain:.6f}dB[n];"
                   f"[1:a:0]{common},volume={music_gain:.6f}dB[m];"
                   "[n][m]amix=inputs=2:duration=first:normalize=0,"
                   "alimiter=limit=0.794328:level=0:latency=1[out]")
    else:
        music_gain = None
        filters = f"[0:a:0]{common},volume={gain:.6f}dB,alimiter=limit=0.794328:level=0:latency=1[out]"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mix-", dir=output.parent) as tmp:
        mixed = Path(tmp) / "mixed.wav"
        subprocess.run(args + ["-filter_complex", filters, "-map", "[out]",
                               "-t", f"{duration:.6f}", "-c:a", "pcm_s16le", str(mixed)], check=True)
        actual_duration = audio_duration(mixed)
        if abs(actual_duration - duration) > .04:
            raise ValueError("Mixed audio duration differs from narration by over 40 ms.")
        final_measure = measure(mixed)
        report = {"target_lufs": target_lufs, "music_offset_lu": music_db if music else None,
                  "narration_gain_db": gain, "music_gain_db": music_gain,
                  "original_narration_loudness": source, "output_loudness": final_measure,
                  "narration_seconds": duration, "output_seconds": actual_duration,
                  "output": str(output)}
        measured = final_measure["integrated_lufs"]
        peak = final_measure["true_peak_dbtp"]
        report["status"] = ("WITHIN_TARGET" if measured is not None and peak is not None
                            and abs(measured - target_lufs) <= 3 and peak <= -1 else "REVIEW")
        with output.open("xb") as target:
            try:
                with mixed.open("rb") as f:
                    shutil.copyfileobj(f, target)
            except BaseException:
                target.close()
                output.unlink(missing_ok=True)
                raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--narration", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--music")
    parser.add_argument("--target-lufs", type=float, default=-21)
    parser.add_argument("--music-db", type=float, default=-20)
    args = parser.parse_args()
    try:
        report = mix_audio(args.narration, args.output, music=args.music,
                           target_lufs=args.target_lufs, music_db=args.music_db)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["status"] == "WITHIN_TARGET" else 3


if __name__ == "__main__":
    raise SystemExit(main())
