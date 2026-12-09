import tempfile
import unittest
from pathlib import Path

from caption_builder import Word, extract_words, group_words, save_captions
from align_audio import make_report, reference_difference
from subtitles import read_srt, estimated_width
from sync_check import read_words


class CaptionBuilderTests(unittest.TestCase):
    def test_alignment_missing(self):
        with self.assertRaises(ValueError):
            extract_words({"word_segments": [{"word": "1951"}]})

    def test_overlap(self):
        with self.assertRaises(ValueError):
            extract_words({"word_segments": [
                {"word": "one", "start": 0, "end": .6},
                {"word": "two", "start": .5, "end": 1}]})

    def test_width_and_export(self):
        words = [Word("가나다라마", 0, .5), Word("바사아자차", .5, 1),
                 Word("카타파하", 1, 1.5)]
        cues = group_words(words)
        self.assertEqual(len(cues), 2)
        for cue in cues:
            self.assertLessEqual(estimated_width(cue.text, 70) + 6, 972)
        with tempfile.TemporaryDirectory() as tmp:
            save_captions(words, cues, tmp)
            self.assertEqual(read_srt(Path(tmp) / "captions.srt"), cues)
            self.assertEqual(len(read_words(Path(tmp) / "word_times.csv")), 3)

    def test_sentence_pause_and_duration(self):
        words = [Word("Hello.", 0, .3), Word("Next", .3, .6),
                 Word("pause", 1.2, 1.4), Word("again", 1.4, 2.0)]
        self.assertEqual(len(group_words(words, max_duration=.7)), 4)

    def test_reference_difference(self):
        self.assertIsNone(reference_difference("Hello, world!", "hello world"))
        diff = reference_difference("El sol guía", "El sol brilla")
        self.assertEqual(diff["first_mismatch_normalized_index"], 5)
        self.assertEqual(diff["recognized_excerpt"], "elsolguía")
        self.assertEqual(diff["reference_excerpt"], "elsolbrilla")

    def test_reference_check(self):
        words = [Word("안녕", .1, .5), Word("세계", .6, 1)]
        cues = group_words(words)
        report = make_report(words, cues, 2, "안녕 세계", "안녕 세계")
        self.assertEqual(report["status"], "CONSISTENT_WITH_GENERATED_ALIGNMENT_REVIEW_REQUIRED")
        self.assertFalse(report["independent_acoustic_verification"])
        self.assertEqual(make_report(words, cues, 2, "안녕 세계", "다른 말")["status"], "FAIL")
        self.assertEqual(make_report(words, cues, 2, "안녕 세계 추가")["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
