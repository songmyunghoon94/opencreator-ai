# OpenCreator AI

Early-stage open-source tooling for local multimedia production on modest hardware. The project combines still images, video clips, narration and optional subtitles into an MP4 without requiring a GPU or paid API. The multi-scene montage is experimental.

## Current functionality

- CPU-based FFmpeg rendering to 1080 × 1920 (shorts) or 1920 × 1080 (landscape).
- Ordered image/video montage with narration-driven scene timing, trimming, freeze/loop options and output metadata checks.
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

## Multi-scene montage (experimental)

Combine ordered images and video clips with one narration track. No GPU or paid API is required.

```powershell
python montage.py --visuals scene01.png scene02.mp4 scene03.jpg --audio narration.wav --output montage.mp4 --preset shorts --subtitles captions.srt --font-size 70 --subtitle-position 60 --outline 3 --font "Malgun Gothic"
```

By default all visual sources are used once in the supplied order, dividing the narration duration equally at 25 fps. Longer video clips are trimmed; shorter ones freeze on their last frame by default. Use `--short-video loop` to repeat a short clip instead. Original video-clip audio is discarded; only the narration is included. `--fit contain` preserves the entire picture with padding; `--fit cover` fills the frame by cropping. Transitions are hard cuts.

For fixed scene lengths use `--scene-seconds 10`. Sources are cycled in the supplied order until the audio ends, and the last scene is shortened. If narration ends before all sources are used, later sources are not included. This is duration-based editing, not semantic scene matching. The total frame count is rounded up to the next 25-fps frame.

Add `--plan-only` to print the timeline JSON without rendering. Optional `--word-times word_times.csv` checks subtitles against supplied word intervals and rejects detected mismatches before rendering. Without word times, subtitle validation is timing-only, not acoustic verification.

The renderer checks each intermediate scene frame count and validates the final MP4 dimensions, frame rate, codecs, and audio/video duration against the narration (120 ms tolerance). Output is not overwritten; temporary files are cleaned up. It prints a JSON timeline and output check. Rendering many scenes can consume substantial CPU time and temporary disk space. Visual quality, actual caption placement and speech alignment still require review. Real mixed-media CI tests and Windows-specific rendering validation should be checked before production use.

## Desktop interface (experimental)

Run `python gui.py` in the project directory. Select visuals in the desired order, choose narration and optional music/subtitles, set the video format, and select a new output directory. The desktop interface invokes the same production CLI and shows its logs; it requires Tkinter (normally available with the standard Windows Python installer). The WhisperX environment must be used if automatic alignment is enabled.

The GUI command-building logic is tested separately. A real Tkinter window smoke test passed on Windows and Linux ([run](https://github.com/songmyunghoon94/opencreator-ai/actions/runs/48257278297)), including clip reordering/removal and option-to-command construction. Full user-driven rendering and layout on the user's PC remain unverified.

## One-command production (experimental)

```powershell
python produce.py --visuals scene01.png scene02.mp4 scene03.jpg --narration narration.wav --output-dir output/project01 --preset shorts --scene-seconds 10 --subtitles captions.srt --word-times word_times.csv --music background.mp3 --normalize
```

For automatic WhisperX captions, install the optional dependency and replace `--subtitles` and `--word-times` with `--auto-align --language ko --reference narration.txt`. If speech recognition differs from the reference, the pipeline stops before rendering and the alignment report shows the first normalized mismatch. Optional `--model medium --device cpu --batch-size 2` selects a larger recognizer; its performance and accuracy require separate validation.

The output directory must be new. It contains `final.mp4` on successful rendering and `production_report.json` with stage results and quality flags. Optional mixing creates `mixed.wav`; optional automatic alignment creates an `alignment/` folder. A technically successful video still requires visual and acoustic review.

## Technical quality control

```powershell
python quality_check.py --video final.mp4 --preset shorts --narration narration.wav --subtitles captions.srt --word-times word_times.csv
```

Checks full stream decoding, resolution, 25 fps, H.264/AAC, stream durations, black intervals, silence, integrated loudness, true peak, and supplied subtitle timing. Defaults: black intervals ≥0.5 s, silence ≥2 s at -45 dB, -21 LUFS ±3 and peak ≤-1 dBTP. Exit 0 is technical pass, 1 failure, 2 invalid input or execution error, 3 review. Black scenes and silence may be intentional. Supplied subtitle timing is not proof of actual on-screen appearance or speech alignment. With mixed music, silence detection analyzes the mixed audio, not isolated narration.

## Narration and music mixing

```powershell
python audio_mix.py --narration narration.wav --music background.mp3 --output mixed.wav --target-lufs -21 --music-db -20
```

Music is optional and loops to the narration duration. The tool measures source loudness and applies bounded gain, a quieter music loudness target and a sample-peak limiter, then measures the output again. It does not guarantee exact final LUFS or true-peak compliance; review the report. Use authorized music and source media.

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

A single long word can exceed the target duration; a word that exceeds the width limit is rejected. Formatting, Arabic digits versus spoken number words, and ASR errors can cause reference mismatch. Review failures manually. Exit 0 means internally consistent generated timestamps, **not** independently verified acoustic accuracy. Exit 1 means mismatch; exit 2 means execution or alignment error. A real English synthetic-speech CPU test passed on Linux; the Korean and Spanish baseline failed the exact reference gate. See [validation record](VALIDATION.md). To retry with a larger model, add `--retry-model medium` to `align_audio.py` or `produce.py`. The report records each attempt and normalized character error rate (exact edit distance for bounded-size inputs). It chooses the best available attempt without replacing recognized speech with the reference. Actual accuracy improvement, Windows real-model execution, CUDA and longer speech require separate validation.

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

The multilingual smoke workflow tests synthetic English, Korean and Spanish. The [duration benchmark](https://github.com/songmyunghoon94/opencreator-ai/actions/workflows/whisperx-duration.yml) offers approximately one-minute and thirty-minute repeated synthetic speech, capturing CPU wall time and peak memory. The [long-video benchmark](https://github.com/songmyunghoon94/opencreator-ai/actions/workflows/long-video.yml) renders and checks one-minute and thirty-minute Full HD outputs with generated color images, tones and subtitles. The [independent synthetic timing benchmark](https://github.com/songmyunghoon94/opencreator-ai/actions/workflows/independent-sync.yml) compares WhisperX intervals with sample-clock activity envelopes from individually synthesized words; this is independent of WhisperX but not human phonetic ground truth. These tests are not substitutes for real narration or GPU validation.

## Roadmap

See [ROADMAP.md](ROADMAP.md). The optional WhisperX adapter is experimental. Independent acoustic verification, ComfyUI, TTS and additional automation are planned.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Repository code is MIT licensed; FFmpeg, other third-party components and media retain their own licenses.
