"""Create independent, sample-clock synthetic word timing fixtures using eSpeak NG.

These are isolated synthesized words, not human-annotated natural speech.
The reference uses waveform activity and concatenation offsets, never WhisperX.
"""
import argparse
import csv
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import wave


def active_bounds(samples, rate, threshold_db=-45):
    if not samples or rate <= 0:
        raise ValueError("Empty samples or invalid sample rate.")
    block = max(1, round(rate * .005))
    threshold = 32768 * 10 ** (threshold_db / 20)
    active = []
    for start in range(0, len(samples), block):
        window = samples[start:start + block]
        rms = math.sqrt(sum(x * x for x in window) / len(window))
        if rms >= threshold:
            active.append(start)
    if not active:
        raise ValueError("No active synthesized speech.")
    return active[0], min(len(samples), active[-1] + block)


def fixture(folder, words, voice="en-us"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    intervals, assembled = [], []
    rate = None
    cursor = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, word in enumerate(words):
            path = Path(tmp) / f"word-{i}.wav"
            subprocess.run(["espeak-ng", "-v", voice, "-s", "135", "-w", str(path), word], check=True)
            with wave.open(str(path), "rb") as f:
                if f.getsampwidth() != 2 or f.getnchannels() != 1:
                    raise ValueError("Expected mono PCM16 fixture.")
                if rate is None:
                    rate = f.getframerate()
                    lead = round(rate * .4)
                    assembled.append(b"\0" * (2 * lead))
                    cursor += lead
                elif rate != f.getframerate():
                    raise ValueError("Fixture sample rates differ.")
                raw = f.readframes(f.getnframes())
            samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)
            start, end = active_bounds(samples, rate)
            part = raw[start*2:end*2]
            intervals.append((word, cursor / rate, (cursor + end - start) / rate))
            gap = round(rate * .25)
            assembled.extend([part, b"\0" * (2 * gap)])
            cursor += end - start + gap
    with wave.open(str(folder / "speech.wav"), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        f.writeframes(b"".join(assembled))
    with (folder / "reference.csv").open("x", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["word", "start", "end"])
        out.writerows((w, f"{a:.6f}", f"{b:.6f}") for w, a, b in intervals)
    (folder / "reference.txt").write_text(" ".join(words), encoding="utf-8")
    (folder / "provenance.txt").write_text(
        "Independent synthetic activity-envelope reference: isolated eSpeak NG words, "
        "5 ms RMS blocks, -45 dBFS activity threshold, exact sample offsets, 250 ms inter-word gaps. "
        "Not human phonetic ground truth or a natural-speech accuracy benchmark.\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--voice", default="en-us")
    parser.add_argument("--words", nargs="+", default=["hello", "world", "good", "morning"])
    args = parser.parse_args()
    fixture(args.output_dir, args.words, args.voice)


if __name__ == "__main__":
    main()
