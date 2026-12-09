# OpenCreator AI

Early-stage open-source tooling for local multimedia production on modest hardware. The first prototype combines a still image, narration and optional existing subtitles into an MP4 without requiring a GPU or paid API.

## Current functionality

- CPU-based FFmpeg rendering to 1080 × 1920 (shorts) or 1920 × 1080 (landscape).
- Aspect-ratio-preserving image scaling and padding.
- Optional UTF-8 SRT burn-in with configurable size, vertical position, outline and font; single-line layout.
- Subtitle timing validation against audio duration and optional externally generated word-level timestamps. Optional WhisperX transcription and word alignment are available as an experimental pipeline.
- H.264 video and AAC audio; refuses to overwrite existing output.

## Requirements

Python 3.10 or newer, and FFmpeg on PATH with libx264, AAC and (for subtitles) libass support. Install fonts for the subtitle language on your system. No Python packages are required for this prototype.

## Quick start

Clone this repository and run from its root:

```sh
python main.py --help
python main.py --image cover.png --audio narration.wav --output output.mp4 --preset shorts
python main.py --image cover.png --audio narration.wav --subtitles captions.srt --output subtitled.mp4 --preset landscape
```

Use your own authorized input files. Output paths must not already exist.

## Subtitle styling and sync checks

```sh
python main.py --image cover.png --audio narration.wav --subtitles captions.srt --output styled.mp4 --font-size 70 --subtitle-position 60 --outline 3 --font "Malgun Gothic"
```

Defaults: ASS font size 70, white text, black outline 3, horizontal center and vertical center at 60% from the top. The ASS canvas matches the output resolution; actual glyph height depends on the selected font. Existing multiline cues are joined into one line; cues estimated to exceed 90% of the frame width are rejected rather than automatically wrapped. The width check is a heuristic, so visually review the result. Install a font supporting your language. Only plain-text SRT is supported; use non-overlapping cues.

Check subtitle timing:

```sh
python sync_check.py --audio narration.wav --subtitles captions.srt
python sync_check.py --audio narration.wav --subtitles captions.srt --word-times word_times.csv --tolerance-ms 150
```

CSV columns: `word,start,end` (seconds), in chronological order, with non-overlapping words and the same complete narration as the subtitles. Example:

```csv
word,start,end
Hello,0.10,0.45
world,0.50,0.90
```

The JSON report compares each cue with the first and last matching aligned word, validates text coverage and audio duration, and flags errors beyond the configured tolerance. Exit codes: 0 = pass against supplied alignment, 1 = mismatch, 2 = invalid input/tool error, 3 = timing-only check without alignment. Supplied word times must be independently generated from the same audio; a pass does not prove their accuracy. No direct listening, acoustic alignment or automatic correction is performed.

## Experimental speech-to-caption pipeline

Install the optional dependency in a dedicated environment. On Windows (PowerShell):

```powershell
python -m venv .venv-whisperx
.\.venv-whisperx\Scripts\python.exe -m pip install -r requirements-whisperx.txt
.\.venv-whisperx\Scripts\python.exe align_audio.py --audio narration.wav --language ko --reference narration.txt --output-dir output/alignment
```

CPU, int8, small model and batch size 4 are the defaults. The first run downloads speech and language-specific alignment models. Optional CUDA mode requires a compatible PyTorch/CUDA/cuDNN installation; GPU memory usage has not been benchmarked. See [WhisperX upstream instructions](https://github.com/m-bain/whisperX). Use `--language en` or `--language es` for English/Spanish. Omit `--reference` to transcribe without an original script.

The pipeline aligns the recognized transcript, not an arbitrary supplied script. It rejects missing or overlapping word intervals rather than fabricating times, groups words into one-line cues using a width heuristic, pauses, punctuation and a target maximum cue duration (3.5 seconds), then exports:

- `word_times.csv`: measured word intervals.
- `captions.srt`: grouped cues.
- `recognized.txt`: ASR transcript.
- `sync_report.json`: coverage, timing and optional original-script comparison.

A single long word can exceed the target duration; a word that exceeds the width limit is rejected. Formatting, Arabic digits versus spoken number words, and ASR errors can cause reference mismatch. Review failures manually. Exit 0 means internally consistent generated timestamps, **not** independently verified acoustic accuracy. Exit 1 means mismatch; exit 2 means execution or alignment error. A real English synthetic-speech CPU test passed on Linux; see [validation record](VALIDATION.md). Korean/Spanish, Windows real-model execution, CUDA and longer speech require separate validation.

After reviewing the report, render using matching settings:

```powershell
python main.py --image cover.png --audio narration.wav --subtitles output/alignment/captions.srt --output final.mp4 --preset shorts --font-size 70 --subtitle-position 60 --outline 3 --font "Malgun Gothic"
```

## Reproducible demo

Generate synthetic media and render a two-second example without supplying any media or API key:

```sh
python demo.py
```

The result is `demo-output/demo.mp4`. To run again, use a new folder, e.g. `python demo.py --directory demo-output-2 --preset landscape`.

On Windows, `powershell -NoProfile -File install.ps1` checks prerequisites; it does not install packages or change system settings. If script execution is blocked, run the Python demo directly after checking `python --version`, `ffmpeg -version` and `ffprobe -version`.

## Tests

```sh
python -m unittest discover -s tests -v
```

Unit tests use mocked FFmpeg calls. Real integration tests render both presets with synthetic media and use ffprobe to check dimensions, codecs and duration. Set `OPENCREATOR_REAL_TESTS=1` to enable them (PowerShell: `$env:OPENCREATOR_REAL_TESTS = '1'`). GitHub Actions is configured to run real integration tests on Linux; Windows real rendering requires separate validation. No public usage or dependency statistics are claimed.

## Independent timing benchmark

Compare generated word boundaries with a separate, independently annotated `word,start,end` CSV. Both files must describe the same audio and contain identical normalized word sequences.

```sh
python benchmark_alignment.py --generated output/alignment/word_times.csv --reference annotated_word_times.csv --tolerance-ms 150
```

Reports per-word start/end errors, mean and maximum absolute boundary error, and percentage of words within tolerance. This tool cannot authenticate the reference annotation. Do not reuse the generated CSV as a reference.

The multilingual smoke workflow tests synthetic English, Korean and Spanish. The manually triggered [duration benchmark](https://github.com/songmyunghoon94/opencreator-ai/actions/workflows/whisperx-duration.yml) offers approximately one-minute and thirty-minute repeated synthetic speech, capturing CPU wall time and peak memory. These tests are not substitutes for real narration or GPU validation.

## Roadmap

See [ROADMAP.md](ROADMAP.md). The optional WhisperX adapter is experimental. Independent acoustic verification, ComfyUI, TTS and additional automation are planned.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Repository code is MIT licensed; FFmpeg, other third-party components and media retain their own licenses.
