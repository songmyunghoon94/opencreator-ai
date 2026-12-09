# OpenCreator AI

Early-stage open-source tooling for local multimedia production on modest hardware. The first prototype combines a still image, narration and optional existing subtitles into an MP4 without requiring a GPU or paid API.

## Current functionality

- CPU-based FFmpeg rendering to 1080 × 1920 (shorts) or 1920 × 1080 (landscape).
- Aspect-ratio-preserving image scaling and padding.
- Optional UTF-8 SRT burn-in with configurable size, vertical position, outline and font; single-line layout.
- Subtitle timing validation against audio duration and optional externally generated word-level timestamps. No automatic transcription or forced alignment yet.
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

## Roadmap

See [ROADMAP.md](ROADMAP.md). WhisperX alignment, ComfyUI, TTS and additional automation are planned, not implemented.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Repository code is MIT licensed; FFmpeg, other third-party components and media retain their own licenses.
