"""Local still-image video renderer using Python and FFmpeg."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from subtitles import read_srt, write_ass

SIZES = {"shorts": (1080, 1920), "landscape": (1920, 1080)}


def render(image, audio, output, preset="shorts", subtitles=None, *,
           font_size=70, position=60, outline=3, font="sans-serif"):
    """Render a still image and narration; optionally burn an existing SRT."""
    image, audio, output = (Path(p).resolve() for p in (image, audio, output))
    if preset not in SIZES:
        raise ValueError("Unknown preset")
    for source in (image, audio):
        if not source.is_file():
            raise ValueError(f"Input file not found: {source}")
    if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".ppm"}:
        raise ValueError("Use a PNG, JPEG or PPM still image.")
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output must be an MP4 file.")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    if subtitles is not None:
        subtitles = Path(subtitles).resolve()
        if not subtitles.is_file() or subtitles.suffix.lower() != ".srt":
            raise ValueError("Provide an existing UTF-8 SRT file.")
        cues = read_srt(subtitles)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("FFmpeg is required on PATH.")
    output.parent.mkdir(parents=True, exist_ok=True)
    w, h = SIZES[preset]
    filters = (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )
    with tempfile.TemporaryDirectory(prefix="opencreator-", dir=output.parent) as temp:
        folder = Path(temp)
        if subtitles is not None:
            write_ass(cues, folder / "captions.ass", w, h, font_size, position, outline, font)
            filters += ",subtitles=captions.ass"
        rendered = folder / "render.mp4"
        cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-loop", "1", "-framerate", "25", "-i", str(image),
            "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
            "-vf", filters, "-c:v", "libx264", "-preset", "fast",
            "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            "-n", str(rendered),
        ]
        subprocess.run(cmd, cwd=folder, check=True)
        # Exclusive destination creation avoids overwriting existing media.
        with output.open("xb") as target:
            try:
                with rendered.open("rb") as source:
                    shutil.copyfileobj(source, target)
            except BaseException:
                target.close()
                output.unlink(missing_ok=True)
                raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--preset", choices=SIZES, default="shorts")
    parser.add_argument("--subtitles", help="Optional UTF-8 SRT file (burned in)")
    parser.add_argument("--font-size", type=float, default=70)
    parser.add_argument("--subtitle-position", type=float, default=60, help="Center position as percent from top")
    parser.add_argument("--outline", type=float, default=3)
    parser.add_argument("--font", default="sans-serif")
    args = parser.parse_args()
    try:
        path = render(args.image, args.audio, args.output, args.preset, args.subtitles,
                      font_size=args.font_size, position=args.subtitle_position,
                      outline=args.outline, font=args.font)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Created: {path}")


if __name__ == "__main__":
    main()
