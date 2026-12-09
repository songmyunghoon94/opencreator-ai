"""Optional WhisperX transcription and alignment pipeline; CPU-first defaults."""
import argparse
import gc
import json
from pathlib import Path

from caption_builder import extract_words, group_words, save_captions
from main import SIZES
from sync_check import normalized, inspect_sync, audio_duration


def align_audio(path, model_name="small", language=None, device="cpu", batch_size=4):
    try:
        import whisperx
    except ImportError as exc:
        raise RuntimeError("Install optional requirements-whisperx.txt in a separate environment.") from exc
    audio = whisperx.load_audio(str(path))
    model = whisperx.load_model(model_name, device, compute_type="int8",
                               language=language)
    result = model.transcribe(audio, batch_size=batch_size)
    del model
    gc.collect()
    if device == "cuda":
        import torch
        torch.cuda.empty_cache()
    if not result.get("segments"):
        raise ValueError("No speech segments detected.")
    detected = result["language"]
    recognized = " ".join(s["text"] for s in result["segments"])
    align_model, metadata = whisperx.load_align_model(language_code=detected, device=device)
    aligned = whisperx.align(result["segments"], align_model, metadata, audio, device,
                             return_char_alignments=False)
    return aligned, recognized, detected


def reference_difference(recognized, reference):
    """Return the first normalized mismatch and surrounding text, not an accuracy score."""
    actual, expected = normalized(recognized), normalized(reference)
    prefix = 0
    while prefix < min(len(actual), len(expected)) and actual[prefix] == expected[prefix]:
        prefix += 1
    if actual == expected:
        return None
    start = max(0, prefix - 12)
    return {"first_mismatch_normalized_index": prefix,
            "recognized_character_count": len(actual), "reference_character_count": len(expected),
            "recognized_excerpt": actual[start:prefix + 24],
            "reference_excerpt": expected[start:prefix + 24],
            "excerpt_start_index": start}


def transcript_error(recognized, reference):
    """Character edit rate on normalized text; exact Levenshtein for short samples."""
    actual, expected = normalized(recognized), normalized(reference)
    if not expected:
        raise ValueError("Reference text is empty.")
    # Bound quadratic work on long narration. Exact-match needs no distance calculation.
    if actual == expected:
        return {"character_error_rate": 0.0, "edit_distance": 0}
    if len(actual) * len(expected) > 4_000_000:
        return {"character_error_rate": None, "edit_distance": None,
                "reason": "Input too long for bounded exact edit-distance calculation"}
    prev = list(range(len(actual) + 1))
    for i, char in enumerate(expected, 1):
        row = [i]
        for j, other in enumerate(actual, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (char != other)))
        prev = row
    return {"character_error_rate": prev[-1] / len(expected), "edit_distance": prev[-1]}


def make_report(words, cues, duration, recognized, reference=None, tolerance=0.15):
    joined = " ".join(w.text for w in words)
    report = inspect_sync(cues, duration,
                          [(w.start, w.end, normalized(w.text)) for w in words],
                          tolerance)
    report["asr_word_coverage_matches"] = normalized(joined) == normalized(recognized)
    report["reference_text_matches"] = (None if reference is None else
                                        normalized(joined) == normalized(reference))
    report["reference_difference"] = (None if reference is None else reference_difference(joined, reference))
    report["reference_error"] = (None if reference is None else transcript_error(joined, reference))
    report["independent_acoustic_verification"] = False
    if not report["asr_word_coverage_matches"]:
        report["issues"].append("Aligned words do not cover the recognized transcript.")
    if report["reference_text_matches"] is False:
        report["issues"].append("Recognized speech differs from supplied reference text; manual review required.")
    if report["issues"]:
        report["status"] = "FAIL"
    else:
        report["status"] = "CONSISTENT_WITH_GENERATED_ALIGNMENT_REVIEW_REQUIRED"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--output-dir", required=True, help="Must not already exist")
    parser.add_argument("--reference", help="Optional original UTF-8 narration TXT for comparison only")
    parser.add_argument("--language", choices=["ko", "en", "es"], help="Auto-detect if omitted")
    parser.add_argument("--model", default="small")
    parser.add_argument("--retry-model", help="Optional second model if the first attempt fails validation")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--preset", choices=SIZES, default="shorts")
    parser.add_argument("--font-size", type=float, default=70)
    parser.add_argument("--outline", type=float, default=3)
    parser.add_argument("--max-duration", type=float, default=3.5)
    args = parser.parse_args()
    try:
        audio = Path(args.audio)
        folder = Path(args.output_dir)
        if folder.exists():
            raise FileExistsError(f"Output folder exists: {folder}")
        if not audio.is_file() or args.batch_size < 1:
            raise ValueError("Audio must exist and batch size must be positive.")
        reference = Path(args.reference).read_text(encoding="utf-8-sig") if args.reference else None
        if reference is not None and not normalized(reference):
            raise ValueError("Reference text is empty.")
        duration = audio_duration(audio)
        attempts = []
        best = None
        for model_name in dict.fromkeys([args.model] + ([args.retry_model] if args.retry_model else [])):
            try:
                aligned, recognized, language = align_audio(audio, model_name, args.language,
                                                             args.device, args.batch_size)
                words = extract_words(aligned)
                cues = group_words(words, SIZES[args.preset][0], args.font_size,
                                   args.outline, args.max_duration)
                report = make_report(words, cues, duration, recognized, reference)
                error = (report["reference_error"] or {}).get("character_error_rate")
                attempts.append({"model": model_name, "status": report["status"],
                                 "character_error_rate": error})
                rank = (report["status"] == "FAIL", error if error is not None else float("inf"))
                if best is None or rank < best[0]:
                    best = (rank, model_name, words, cues, report, recognized, language)
                if report["status"] != "FAIL":
                    break
            except Exception as exc:
                attempts.append({"model": model_name, "status": "ERROR", "error": str(exc)})
        if best is None:
            raise RuntimeError("All alignment attempts failed: " + json.dumps(attempts, ensure_ascii=False))
        _, selected_model, words, cues, report, recognized, language = best
        report["attempts"] = attempts
        report.update({"language": language, "model": selected_model, "device": args.device,
                       "alignment_source": "WhisperX ASR transcript", "preset": args.preset,
                       "font_size": args.font_size, "outline": args.outline})
        folder.mkdir(parents=True, exist_ok=False)
        save_captions(words, cues, folder)
        (folder / "recognized.txt").write_text(recognized, encoding="utf-8")
        (folder / "sync_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
    except Exception as exc:
        parser.exit(2, f"Alignment failed: {exc}\n")
    print(f"{report['status']}: {folder}")
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
