import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from demo import make_assets
from montage import FPS, plan_scenes, render_montage, timeline


class PlanningTests(unittest.TestCase):
    def test_equal_frame_allocation(self):
        scenes = plan_scenes(["a.png", "b.mp4", "c.jpg"], 2.01)
        self.assertEqual([s.frames for s in scenes], [17, 17, 17])
        self.assertEqual([s.first_frame for s in scenes], [0, 17, 34])
        self.assertEqual(sum(s.frames for s in scenes), 51)

    def test_fixed_scene_cycle_and_tail(self):
        scenes = plan_scenes(["a.png", "b.mp4"], 2.1, 0.8)
        self.assertEqual([s.source.name for s in scenes], ["a.png", "b.mp4", "a.png"])
        self.assertEqual([s.frames for s in scenes], [20, 20, 13])
        self.assertAlmostEqual(timeline(scenes, 2.1)["scenes"][-1]["end"], 53 / FPS)

    def test_invalid_plans(self):
        for sources, duration, step in [([], 2, None), (["a"], 0, None),
                (["a"], float("nan"), None), (["a"], 2, 0),
                (["a", "b"], .04, None)]:
            with self.subTest(sources=sources, duration=duration, step=step):
                with self.assertRaises(ValueError):
                    plan_scenes(sources, duration, step)


@unittest.skipUnless(os.environ.get("OPENCREATOR_REAL_TESTS") == "1",
                     "Set OPENCREATOR_REAL_TESTS=1 to run FFmpeg tests")
class MontageIntegrationTests(unittest.TestCase):
    def test_mixed_sources_and_narration(self):
        with tempfile.TemporaryDirectory(prefix="montage test ") as tmp:
            root = Path(tmp)
            _, audio, captions = make_assets(root)
            red, green, blue = (root / n for n in ("red.ppm", "short clip.mp4", "blue.ppm"))
            for image, color in [(red, bytes([240, 10, 10])), (blue, bytes([10, 10, 240]))]:
                image.write_bytes(b"P6\n64 48\n255\n" + color * (64 * 48))
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                            "-i", "color=c=lime:s=80x60:r=15:d=0.2",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(green)], check=True)
            for preset, fit, short in [("shorts", "contain", "freeze"),
                                       ("landscape", "cover", "loop")]:
                with self.subTest(preset=preset):
                    output = root / f"{preset}.mp4"
                    report = render_montage([red, green, blue], audio, output, preset=preset,
                                            fit=fit, short_video=short, subtitles=captions)
                    self.assertEqual(report["planned_frames"], 50)
                    self.assertEqual(report["subtitle_check"], "TIMING_ONLY_UNVERIFIED")
                    self.assertAlmostEqual(report["output_check"]["audio_seconds"], 2, delta=.12)
                    self.assertAlmostEqual(report["output_check"]["video_seconds"], 2, delta=.12)
                    # Sample the center of a frame well inside each scene,
                    # above the subtitle location; verify source ordering.
                    for t, channel in [(.2, 0), (1.1, 1), (1.7, 2)]:
                        rgb = subprocess.check_output([
                            "ffmpeg", "-v", "error", "-ss", str(t), "-i", str(output),
                            "-frames:v", "1", "-vf",
                            "crop=16:16:(iw-16)/2:(ih-16)/2,scale=1:1,format=rgb24",
                            "-f", "rawvideo", "-"
                        ])
                        self.assertEqual(len(rgb), 3)
                        self.assertGreater(rgb[channel], max(rgb[i] for i in range(3) if i != channel) + 40)
                    with self.assertRaises(ValueError):
                        render_montage([red, green, blue], audio, output)


if __name__ == "__main__":
    unittest.main()
