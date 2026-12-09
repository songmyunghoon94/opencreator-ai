# OpenCreator AI

Early-stage open-source tooling for local multimedia production on modest hardware. The first prototype combines a still image, narration and optional existing subtitles into an MP4 without requiring a GPU or paid API.

## Current functionality

- CPU-based FFmpeg rendering to 1080 × 1920 (shorts) or 1920 × 1080 (landscape).
- Aspect-ratio-preserving image scaling and padding.
- Optional UTF-8 SRT subtitle burn-in; no automatic transcription or alignment yet.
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
