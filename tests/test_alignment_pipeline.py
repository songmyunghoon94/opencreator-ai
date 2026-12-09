"""Test complete CLI outputs using a controlled WhisperX API double."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
import wave

import align_audio
from subtitles import read_srt, estimated_width


class AlignmentPipelineTests(unittest.TestCase):
    def exercise(self, reference, expected_exit):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "speech.wav"
            with wave.open(str(audio), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                f.writeframes(b"\0" * 64000)
            script = root / "script.txt"
            script.write_text(reference, encoding="utf-8")
            folder = root / "result"
            segments = [{"start": 0.1, "end": 1.5, "text": "안녕하세요 여러분."}]
            word_segments = [{"word": "안녕하세요", "start": .1, "end": .8},
                             {"word": "여러분.", "start": .9, "end": 1.5}]
            model = Mock()
            model.transcribe.return_value = {"segments": segments, "language": "ko"}
            backend = types.SimpleNamespace(
                load_audio=Mock(return_value="decoded audio"),
                load_model=Mock(return_value=model),
                load_align_model=Mock(return_value=("aligner", "metadata")),
                align=Mock(return_value={"word_segments": word_segments}),
            )
            with patch.dict(sys.modules, {"whisperx": backend}), \
                 patch("align_audio.audio_duration", return_value=2.0), \
                 patch.object(sys, "argv", ["align_audio.py", "--audio", str(audio),
                     "--reference", str(script), "--language", "ko",
                     "--output-dir", str(folder)]):
                self.assertEqual(align_audio.main(), expected_exit)
            backend.load_model.assert_called_once_with("small", "cpu", compute_type="int8", language="ko")
            model.transcribe.assert_called_once_with("decoded audio", batch_size=4)
            backend.load_align_model.assert_called_once_with(language_code="ko", device="cpu")
            backend.align.assert_called_once_with(segments, "aligner", "metadata",
                "decoded audio", "cpu", return_char_alignments=False)
            with (folder / "word_times.csv").open(encoding="utf-8", newline="") as f:
                words = list(csv.DictReader(f))
            self.assertEqual([(x["word"], x["start"], x["end"]) for x in words],
                             [("안녕하세요", "0.100", "0.800"), ("여러분.", "0.900", "1.500")])
            cues = read_srt(folder / "captions.srt")
            self.assertEqual((cues[0].start, cues[-1].end), (.1, 1.5))
            self.assertTrue(all(estimated_width(c.text, 70) + 6 <= 972 for c in cues))
            self.assertEqual((folder / "recognized.txt").read_text(encoding="utf-8"),
                             "안녕하세요 여러분.")
            report = json.loads((folder / "sync_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["reference_text_matches"], expected_exit == 0)
            self.assertEqual(report["matched_cues"], len(cues))
            self.assertFalse(report["independent_acoustic_verification"])
            self.assertEqual(report["status"], "FAIL" if expected_exit else
                             "CONSISTENT_WITH_GENERATED_ALIGNMENT_REVIEW_REQUIRED")

    def test_complete_mock_pipeline(self):
        self.exercise("안녕하세요 여러분.", 0)

    def test_character_error_rate(self):
        self.assertEqual(align_audio.transcript_error('안녕', '안녕')['character_error_rate'], 0)
        self.assertEqual(align_audio.transcript_error('abc', 'abd')['edit_distance'], 1)
        self.assertAlmostEqual(align_audio.transcript_error('abc', 'abd')['character_error_rate'], 1/3)

    def test_retry_selects_exact_reference_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio, script, folder = root / "speech.wav", root / "script.txt", root / "result"
            audio.touch()
            script.write_text("hello world", encoding="utf-8")
            def result(text):
                words = text.split()
                return ({"word_segments": [
                    {"word": word, "start": i * .5, "end": (i + 1) * .5}
                    for i, word in enumerate(words)]}, text, "en")
            with patch("align_audio.align_audio", side_effect=[result("hello word"), result("hello world")]) as run, \
                 patch("align_audio.audio_duration", return_value=2.0), \
                 patch.object(sys, "argv", ["align_audio.py", "--audio", str(audio),
                    "--reference", str(script), "--output-dir", str(folder),
                    "--retry-model", "medium"]):
                self.assertEqual(align_audio.main(), 0)
                self.assertEqual(run.call_count, 2)
            report = json.loads((folder / "sync_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["model"], "medium")
            self.assertGreater(report["attempts"][0]["character_error_rate"], 0)
            self.assertEqual(report["attempts"][1]["character_error_rate"], 0)
            self.assertFalse(report["independent_acoustic_verification"])

    def test_reference_mismatch_writes_report(self):
        self.exercise("안녕하세요 세상.", 1)


if __name__ == "__main__":
    unittest.main()
