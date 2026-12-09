import unittest
from pathlib import Path

from gui import build_command


class GuiCommandTests(unittest.TestCase):
    def test_order_and_path_arguments(self):
        args = build_command(["first image.png", "second clip.mp4"],
                             {"narration": "voice file.wav", "output_dir": "new result",
                              "preset": "shorts", "font_size": "70", "normalize": True})
        index = args.index("--visuals")
        self.assertEqual(args[index+1:index+3], [str(Path("first image.png").resolve()),
                                                  str(Path("second clip.mp4").resolve())])
        self.assertIn("--normalize", args)
        self.assertEqual(args[args.index("--font-size")+1], "70")

    def test_auto_alignment_flags(self):
        args = build_command(["a.png"], {"narration": "a.wav", "output_dir": "out",
                             "auto_align": True, "language": "ko", "model": "medium",
                             "device": "cpu", "batch_size": "2"})
        self.assertIn("--auto-align", args)
        self.assertEqual(args[args.index("--model")+1], "medium")

    def test_conflicts(self):
        for extra in ({"auto_align": True, "subtitles": "a.srt"},
                      {"reference": "a.txt"}, {"word_times": "a.csv"}):
            with self.assertRaises(ValueError):
                build_command(["a.png"], {"narration": "a.wav", "output_dir": "out", **extra})


if __name__ == "__main__":
    unittest.main()
