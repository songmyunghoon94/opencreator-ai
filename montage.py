"""CPU-first ordered image/video montage with narration-driven timing."""
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from main import SIZES
from subtitles import read_srt, write_ass
from sync_check import audio_duration, inspect_sync, read_words

FPS = 25
IMAGES = {".png", ".jpg", ".jpeg", ".ppm", ".bmp"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


@dataclass(frozen=True)
class Scene:
    source: Path
    first_frame: int
    frames: int

    @property
    def duration(self):
        return self.frames / FPS


def plan_scenes(sources, duration, scene_seconds=None):
    """Use all sources in order, or cycle them at a requested scene length."""
    if not math.isfinite(duration) or duration <= 0 or not sources:
        raise ValueError("Provide at least one source and positive audio duration.")
    sources = [Path(p) for p in sources]
    total = math.ceil(duration * FPS - 1e-9)
    if total < 1:
        raise ValueError("Audio is shorter than one output frame.")
    if scene_seconds is None:
        if len(sources) > total:
            raise ValueError("Too many sources for the number of video frames.")
        base, extra = divmod(total, len(sources))
        lengths = [base + (i < extra) for i in range(len(sources))]
    else:
        if not math.isfinite(scene_seconds) or scene_seconds <= 0:
            raise ValueError("Scene length must be positive.")
        step = max(1, round(scene_seconds * FPS))
        count = math.ceil(total / step)
        if count > 2000:
            raise ValueError("More than 2000 scenes; increase scene length.")
        lengths = [min(step, total - i * step) for i in range(count)]
    if len(lengths) > 2000:
        raise ValueError("A maximum of 2000 scenes is supported.")
    result, start = [], 0
    for i, length in enumerate(lengths):
        result.append(Scene(sources[i % len(sources)], start, length))
        start += length
    return result


def timeline(scenes, duration):
    return {"fps": FPS, "narration_seconds": duration,
            "planned_frames": sum(s.frames for s in scenes),
            "scenes": [{"source": str(s.source), "start": s.first_frame / FPS,
                        "end": (s.first_frame + s.frames) / FPS,
                        "frames": s.frames} for s in scenes]}


def probe_video(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path)
    ], text=True))


def validate_output(path, size, duration):
    data = probe_video(path)
    video = [s for s in data["streams"] if s["codec_type"] == "video"]
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) != 1:
        raise ValueError("Expected one video and one audio stream.")
    v, a = video[0], audio[0]
    if ((v["width"], v["height"]) != size or v["codec_name"] != "h264"
            or a["codec_name"] != "aac" or v["avg_frame_rate"] != "25/1"):
        raise ValueError("Output format does not match the requested preset.")
    vd, ad = float(v["duration"]), float(a["duration"])
    if not all(math.isfinite(d) and abs(d - duration) <= 0.12 for d in (vd, ad)):
        raise ValueError(f"Output duration mismatch: video={vd}, audio={ad}, expected={duration}")
    return {"width": v["width"], "height": v["height"], "video_codec": v["codec_name"],
            "audio_codec": a["codec_name"], "video_seconds": vd, "audio_seconds": ad,
            "duration_tolerance_seconds": 0.12}


def render_montage(sources, audio, output, *, preset="shorts", scene_seconds=None,
                   fit="contain", short_video="freeze", subtitles=None, word_times=None,
                   font_size=70, position=60, outline=3, font="sans-serif",
                   plan_only=False):
    if preset not in SIZES or fit not in ("contain", "cover") or short_video not in ("freeze", "loop"):
        raise ValueError("Invalid montage settings.")
    sources = [Path(p).resolve() for p in sources]
    audio, output = Path(audio).resolve(), Path(output).resolve()
    if not audio.is_file():
        raise ValueError("Narration file not found.")
    for source in sources:
        if not source.is_file() or source.suffix.lower() not in IMAGES | VIDEOS:
            raise ValueError(f"Unsupported or missing visual: {source}")
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Use a new MP4 output path.")
    if word_times is not None and subtitles is None:
        raise ValueError("Word times require subtitles.")
    duration = audio_duration(audio)
    scenes = plan_scenes(sources, duration, scene_seconds)
    report = timeline(scenes, duration)
    cues = read_srt(subtitles) if subtitles is not None else None
    if cues is not None:
        sync = inspect_sync(cues, duration, read_words(word_times) if word_times else None)
        if sync["status"] == "FAIL":
            raise ValueError("Subtitle timing check failed: " + "; ".join(sync["issues"]))
        report["subtitle_check"] = sync["status"]
    if plan_only:
        return report
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required on PATH.")
    w, h = SIZES[preset]
    if fit == "contain":
        scale = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                 f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
    else:
        scale = (f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,"
                 f"crop={w}:{h}")
    output.parent.mkdir(parents=True, exist_ok=True)
    base = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n"]
    encoding = ["-c:v", "libx264", "-preset", "fast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-video_track_timescale", "25000"]
    with tempfile.TemporaryDirectory(prefix="montage-", dir=output.parent) as temp:
        root = Path(temp)
        names = []
        if cues is not None:
            write_ass(cues, root / "captions.ass", w, h, font_size, position, outline, font)
        for i, scene in enumerate(scenes):
            name = f"scene-{i:05d}.mp4"
            names.append(name)
            still = scene.source.suffix.lower() in IMAGES
            input_opts = ["-loop", "1", "-framerate", str(FPS)] if still else (
                ["-stream_loop", "-1"] if short_video == "loop" else [])
            vf = (f"{scale},setsar=1,fps={FPS},"
                  f"tpad=stop_mode=clone:stop_duration={scene.duration:.6f},"
                  f"trim=end_frame={scene.frames},setpts=N/({FPS}*TB)")
            subprocess.run(base + input_opts + ["-i", str(scene.source), "-map", "0:v:0",
                           "-an", "-sn", "-dn", "-vf", vf, "-frames:v", str(scene.frames),
                           "-map_metadata", "-1", *encoding, name], cwd=root, check=True)
            info = probe_video(root / name)
            stream = next(s for s in info["streams"] if s["codec_type"] == "video")
            if int(stream.get("nb_frames", 0)) != scene.frames:
                raise ValueError(f"Scene {i + 1} has unexpected frame count.")
        (root / "concat.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="ascii")
        final = root / "final.mp4"
        video_opts = (["-vf", "subtitles=captions.ass", *encoding] if cues is not None
                      else ["-c:v", "copy"])
        subprocess.run(base + ["-f", "concat", "-safe", "1", "-i", "concat.txt",
                       "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                       *video_opts, "-c:a", "aac", "-b:a", "192k", "-map_metadata", "-1",
                       "-movflags", "+faststart", str(final)], cwd=root, check=True)
        report["output_check"] = validate_output(final, (w, h), duration)
        with output.open("xb") as target:
            try:
                with final.open("rb") as source:
                    shutil.copyfileobj(source, target)
            except BaseException:
                target.close()
                output.unlink(missing_ok=True)
                raise
    report["output"] = str(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visuals", nargs="+", required=True, help="Ordered image/video paths")
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--preset", choices=SIZES, default="shorts")
    parser.add_argument("--scene-seconds", type=float, help="Fixed scene length; cycles sources")
    parser.add_argument("--fit", choices=["contain", "cover"], default="contain")
    parser.add_argument("--short-video", choices=["freeze", "loop"], default="freeze")
    parser.add_argument("--subtitles")
    parser.add_argument("--word-times")
    parser.add_argument("--font-size", type=float, default=70)
    parser.add_argument("--subtitle-position", type=float, default=60)
    parser.add_argument("--outline", type=float, default=3)
    parser.add_argument("--font", default="sans-serif")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    try:
        report = render_montage(args.visuals, args.audio, args.output, preset=args.preset,
                               scene_seconds=args.scene_seconds, fit=args.fit,
                               short_video=args.short_video, subtitles=args.subtitles,
                               word_times=args.word_times, font_size=args.font_size,
                               position=args.subtitle_position, outline=args.outline,
                               font=args.font, plan_only=args.plan_only)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
