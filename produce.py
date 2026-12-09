"""One-command local production pipeline with explicit review gates."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from audio_mix import mix_audio
from montage import render_montage
from quality_check import inspect_video
from main import SIZES


def produce(visuals, narration, directory, *, preset="shorts", scene_seconds=None,
            fit="contain", short_video="freeze", subtitles=None, word_times=None,
            auto_align=False, reference=None, language=None, model="small", retry_model=None, device="cpu", batch_size=4, music=None,
            normalize=False, target_lufs=-21, music_db=-20, font_size=70,
            position=60, outline=3, font="sans-serif"):
    if auto_align and (subtitles or word_times):
        raise ValueError("Choose auto alignment or supplied subtitles/word times, not both.")
    if not auto_align and (reference or language):
        raise ValueError("Reference and language require auto alignment.")
    if word_times and not subtitles:
        raise ValueError("Word times require subtitles.")
    root = Path(directory).resolve()
    narration = Path(narration).resolve()
    if not narration.is_file():
        raise ValueError("Narration file not found.")
    root.mkdir(parents=True, exist_ok=False)
    report = {"status": "IN_PROGRESS", "stages": {}, "manual_review_required": True}
    report_path = root / "production_report.json"

    def persist():
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    persist()
    try:
        if auto_align:
            alignment = root / "alignment"
            args = [sys.executable, str(Path(__file__).with_name("align_audio.py")),
                    "--audio", str(narration), "--output-dir", str(alignment),
                    "--preset", preset, "--font-size", str(font_size), "--outline", str(outline),
                    "--model", model, "--device", device, "--batch-size", str(batch_size)]
            if retry_model:
                args += ["--retry-model", retry_model]
            if reference:
                args += ["--reference", str(Path(reference).resolve())]
            if language:
                args += ["--language", language]
            result = subprocess.run(args, check=False)
            if (alignment / "sync_report.json").is_file():
                report["stages"]["alignment"] = json.loads(
                    (alignment / "sync_report.json").read_text(encoding="utf-8"))
            if result.returncode:
                raise RuntimeError("Alignment failed or transcript mismatch; review alignment outputs.")
            subtitles, word_times = alignment / "captions.srt", alignment / "word_times.csv"
        track = narration
        if normalize or music:
            track = root / "mixed.wav"
            report["stages"]["audio"] = mix_audio(narration, track, music=music,
                                                  target_lufs=target_lufs, music_db=music_db)
        output = root / "final.mp4"
        report["stages"]["montage"] = render_montage(
            visuals, track, output, preset=preset, scene_seconds=scene_seconds,
            fit=fit, short_video=short_video, subtitles=subtitles, word_times=word_times,
            font_size=font_size, position=position, outline=outline, font=font)
        report["stages"]["quality"] = inspect_video(
            output, preset=preset, narration=narration, subtitles=subtitles,
            word_times=word_times, target_lufs=target_lufs)
        qc = report["stages"]["quality"]["status"]
        report["status"] = ("FAIL" if qc == "FAIL" else "REVIEW_REQUIRED")
        report["video"] = str(output)
    except Exception as exc:
        report["status"] = "FAIL"
        report["error"] = str(exc)
    finally:
        persist()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visuals", nargs="+", required=True)
    parser.add_argument("--narration", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--preset", choices=SIZES, default="shorts")
    parser.add_argument("--scene-seconds", type=float)
    parser.add_argument("--fit", choices=["contain", "cover"], default="contain")
    parser.add_argument("--short-video", choices=["freeze", "loop"], default="freeze")
    parser.add_argument("--subtitles")
    parser.add_argument("--word-times")
    parser.add_argument("--auto-align", action="store_true")
    parser.add_argument("--reference")
    parser.add_argument("--language", choices=["ko", "en", "es"])
    parser.add_argument("--model", default="small")
    parser.add_argument("--retry-model")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--music")
    parser.add_argument("--normalize", action="store_true")
    parser.add_argument("--target-lufs", type=float, default=-21)
    parser.add_argument("--music-db", type=float, default=-20)
    parser.add_argument("--font-size", type=float, default=70)
    parser.add_argument("--subtitle-position", type=float, default=60)
    parser.add_argument("--outline", type=float, default=3)
    parser.add_argument("--font", default="sans-serif")
    args = parser.parse_args()
    options = vars(args)
    visuals, narration, directory = (options.pop(k) for k in ("visuals", "narration", "output_dir"))
    options["position"] = options.pop("subtitle_position")
    try:
        report = produce(visuals, narration, directory, **options)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
