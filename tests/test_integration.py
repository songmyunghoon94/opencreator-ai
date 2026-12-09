"""Real rendering tests; set OPENCREATOR_REAL_TESTS=1 to require FFmpeg."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from demo import make_assets
from main import render, SIZES


@unittest.skipUnless(os.environ.get("OPENCREATOR_REAL_TESTS") == "1",
                     "Set OPENCREATOR_REAL_TESTS=1 to run real FFmpeg tests")
class RealRenderTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(shutil.which("ffmpeg"), "FFmpeg must be on PATH")
        self.assertIsNotNone(shutil.which("ffprobe"), "ffprobe must be on PATH")

    def test_both_presets(self):
        with tempfile.TemporaryDirectory(prefix="creator integration ") as tmp:
            folder = Path(tmp)
            image, audio, captions = make_assets(folder)
            for preset, size in SIZES.items():
                with self.subTest(preset=preset):
                    output = render(image, audio, folder / f"{preset}.mp4", preset,
                                    captions if preset == "shorts" else None)
                    info = json.loads(subprocess.check_output([
                        "ffprobe", "-v", "error", "-show_streams", "-show_format",
                        "-of", "json", str(output)
                    ], text=True))
                    video = next(s for s in info["streams"] if s["codec_type"] == "video")
                    audio_stream = next(s for s in info["streams"] if s["codec_type"] == "audio")
                    self.assertEqual((video["width"], video["height"]), size)
                    self.assertEqual(video["codec_name"], "h264")
                    self.assertEqual(audio_stream["codec_name"], "aac")
                    self.assertAlmostEqual(float(info["format"]["duration"]), 2.0, delta=0.35)
                    self.assertGreater(output.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
