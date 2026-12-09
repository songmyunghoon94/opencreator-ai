import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from audio_mix import gain_for, mix_audio


class AudioMixTests(unittest.TestCase):
    def test_gain(self):
        self.assertEqual(gain_for({"integrated_lufs": -30}, -21), 9)
        self.assertEqual(gain_for({"integrated_lufs": -60}, -21), 24)
        with self.assertRaises(ValueError):
            gain_for({"integrated_lufs": None}, -21)


@unittest.skipUnless(os.environ.get("OPENCREATOR_REAL_TESTS") == "1", "Requires FFmpeg")
class RealAudioMixTests(unittest.TestCase):
    def test_narration_and_music(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            voice, music = root / "voice.wav", root / "music.wav"
            for path, freq, duration in [(voice, 440, 3), (music, 220, 1)]:
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                f"sine=frequency={freq}:sample_rate=48000:duration={duration}",
                                "-c:a", "pcm_s16le", str(path)], check=True)
            report = mix_audio(voice, root / "mixed.wav", music=music)
            self.assertAlmostEqual(report["output_seconds"], 3, delta=.04)
            self.assertIsNotNone(report["output_loudness"]["integrated_lufs"])
            self.assertLessEqual(report["output_loudness"]["true_peak_dbtp"], -1)
            self.assertEqual(report["status"], "WITHIN_TARGET")
            with self.assertRaises(ValueError):
                mix_audio(voice, root / "mixed.wav")


if __name__ == "__main__":
    unittest.main()
