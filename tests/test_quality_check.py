import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from quality_check import inspect_video, intervals, loudness


class QualityTests(unittest.TestCase):
    def test_parse_intervals(self):
        self.assertEqual(intervals("black_start:1 black_end:2 black_duration:1", "black"),
                         [{"start": 1., "end": 2., "seconds": 1.}])
        self.assertEqual(intervals("silence_start: 0.5\nsilence_end: 2.5", "silence"),
                         [{"start": .5, "end": 2.5, "seconds": 2.}])
        self.assertEqual(intervals("silence_start: 2", "silence", 3),
                         [{"start": 2., "end": 3, "seconds": 1.}])

    def test_parse_loudness(self):
        result = loudness('log\n{"input_i":"-21.0","input_tp":"-2.1","input_lra":"0.0"}')
        self.assertEqual(result["integrated_lufs"], -21)
        self.assertEqual(result["true_peak_dbtp"], -2.1)
        self.assertIsNone(loudness('{"input_i":"-inf","input_tp":"-inf"}')["integrated_lufs"])


@unittest.skipUnless(os.environ.get("OPENCREATOR_REAL_TESTS") == "1", "Requires FFmpeg")
class RealQualityTests(unittest.TestCase):
    def test_black_and_silent_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "black.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=320x240:r=25:d=3", "-f", "lavfi", "-i",
                            "anullsrc=r=48000:cl=mono", "-t", "3",
                            "-c:v", "libx264", "-c:a", "aac", str(output)], check=True)
            report = inspect_video(output)
            self.assertTrue(report["decode_ok"])
            self.assertEqual(report["status"], "REVIEW")
            self.assertTrue(report["black_intervals"])
            self.assertTrue(report["silence_intervals"])
            self.assertEqual(inspect_video(output, preset="shorts")["status"], "FAIL")

    def test_no_audio_is_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "mute.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=red:s=320x240:r=25:d=1", "-c:v", "libx264",
                            str(output)], check=True)
            self.assertEqual(inspect_video(output)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
