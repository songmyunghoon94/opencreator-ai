import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from main import render, SIZES


class RendererTests(unittest.TestCase):
    def test_presets(self):
        self.assertEqual(SIZES["shorts"], (1080, 1920))
        self.assertEqual(SIZES["landscape"], (1920, 1080))

    def test_missing_input(self):
        with self.assertRaises(ValueError):
            render("missing.png", "missing.wav", "out.mp4")

    def test_existing_output_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image, audio, output = (root / name for name in ("a.png", "a.wav", "out.mp4"))
            for p in (image, audio, output):
                p.write_bytes(b"test")
            with self.assertRaises(FileExistsError):
                render(image, audio, output)
            self.assertEqual(output.read_bytes(), b"test")

    def test_command_and_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image, audio, output = (root / name for name in ("a.png", "a.wav", "out.mp4"))
            image.touch()
            audio.touch()
            captions = root / "captions.srt"
            captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
            def fake_run(cmd, **kwargs):
                self.assertIn("libx264", cmd)
                self.assertIn("subtitles=captions.ass", cmd[cmd.index("-vf") + 1])
                ass = (Path(kwargs["cwd"]) / "captions.ass").read_text(encoding="utf-8")
                self.assertIn(r"\pos(540,1152)", ass)
                self.assertIn("WrapStyle: 2", ass)
                Path(cmd[-1]).write_bytes(b"mock video")
            with patch("main.shutil.which", return_value="ffmpeg"), patch("main.subprocess.run", side_effect=fake_run):
                render(image, audio, output, subtitles=captions)
            self.assertEqual(output.read_bytes(), b"mock video")


if __name__ == "__main__":
    unittest.main()
