import tempfile
import unittest
from pathlib import Path

from subtitles import Cue, read_srt, write_ass
from sync_check import inspect_sync, read_words


class SubtitleTests(unittest.TestCase):
    def test_single_line_and_position(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt, ass = Path(tmp) / "in.srt", Path(tmp) / "out.ass"
            srt.write_text("1\n00:00:00,100 --> 00:00:01,000\nHello\nworld\n", encoding="utf-8")
            cues = read_srt(srt)
            self.assertEqual(cues[0].text, "Hello world")
            write_ass(cues, ass, 1080, 1920)
            output = ass.read_text(encoding="utf-8")
            self.assertIn(r"\pos(540,1152)\q2", output)
            self.assertIn("70,&H00FFFFFF", output)
            self.assertIn("&H00000000", output)
            self.assertIn(",1,3,0,5,", output)
            self.assertIn("Hello world", output)
            write_ass(cues, ass, 1920, 1080, 55, 75, 4)
            self.assertIn(r"\pos(960,810)", ass.read_text(encoding="utf-8"))

    def test_long_cue_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_ass([Cue(0, 1, "가" * 40)], Path(tmp) / "out.ass", 1080, 1920)

    def test_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "in.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nA\n\n2\n00:00:00,900 --> 00:00:02,000\nB\n")
            with self.assertRaises(ValueError):
                read_srt(srt)

    def test_sync(self):
        cues = [Cue(.1, 1, "안녕 세계")]
        words = [(.1, .5, "안녕"), (.6, 1, "세계")]
        self.assertEqual(inspect_sync(cues, 2)["status"], "TIMING_ONLY_UNVERIFIED")
        self.assertEqual(inspect_sync(cues, 2, words)["status"], "PASS_AGAINST_SUPPLIED_ALIGNMENT")
        self.assertEqual(inspect_sync(cues, 2, [(.3, .5, "안녕"), (.6, 1, "세계")])["status"], "FAIL")
        self.assertEqual(inspect_sync(cues, 2, [(.1, 1, "다른말")])["status"], "FAIL")
        self.assertEqual(inspect_sync(cues, .5)["status"], "FAIL")

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "words.csv"
            path.write_text("word,start,end\nHello,0.1,0.5\nworld,0.6,1\n")
            self.assertEqual(read_words(path), [(.1, .5, "hello"), (.6, 1, "world")])


if __name__ == "__main__":
    unittest.main()
