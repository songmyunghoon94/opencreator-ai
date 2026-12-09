"""Generate synthetic media and render a reproducible local demo."""
import argparse
from pathlib import Path
import math
import struct
import wave

from main import render, SIZES


def make_assets(folder):
    """Create original synthetic image, tone and SRT; never overwrite files."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    image, audio, captions = (folder / n for n in ("demo.ppm", "demo.wav", "demo.srt"))
    if any(p.exists() for p in (image, audio, captions)):
        raise FileExistsError("Demo assets already exist; choose a new directory.")
    width, height = 320, 180
    with image.open("xb") as f:
        f.write(f"P6\n{width} {height}\n255\n".encode("ascii"))
        f.write(bytes(c for y in range(height) for x in range(width)
                      for c in (30 + x * 100 // width, 40 + y * 100 // height, 100)))
    rate = 16000
    with audio.open("xb") as raw:
        with wave.open(raw, "wb") as f:
            f.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            samples = (int(1500 * math.sin(2 * math.pi * 440 * i / rate))
                       for i in range(rate * 2))
            f.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    with captions.open("x", encoding="utf-8") as f:
        f.write("1\n00:00:00,200 --> 00:00:01,800\nOpenCreator AI demo\n")
    return image, audio, captions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default="demo-output")
    parser.add_argument("--preset", choices=SIZES, default="shorts")
    args = parser.parse_args()
    folder = Path(args.directory)
    try:
        image, audio, captions = make_assets(folder)
        output = render(image, audio, folder / "demo.mp4", args.preset, captions)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Created: {output}")


if __name__ == "__main__":
    main()
