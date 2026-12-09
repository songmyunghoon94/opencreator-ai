import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from demo import make_assets
from produce import produce


class PipelineTests(unittest.TestCase):
    def test_alignment_failure_blocks_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, audio, _ = make_assets(root)
            with patch("produce.subprocess.run") as run, patch("produce.render_montage") as render:
                run.return_value.returncode = 1
                report = produce([], audio, root / "result", auto_align=True)
            self.assertEqual(report["status"], "FAIL")
            render.assert_not_called()
            self.assertTrue((root / "result" / "production_report.json").is_file())


@unittest.skipUnless(os.environ.get("OPENCREATOR_REAL_TESTS") == "1", "Requires FFmpeg")
class RealPipelineTests(unittest.TestCase):
    def test_production_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image, audio, captions = make_assets(root)
            report = produce([image, image], audio, root / "result",
                             normalize=True, subtitles=captions)
            self.assertEqual(report["status"], "REVIEW_REQUIRED", report)
            self.assertTrue((root / "result" / "final.mp4").is_file())
            saved = json.loads((root / "result" / "production_report.json").read_text(encoding="utf-8"))
            self.assertTrue(saved["stages"]["quality"]["decode_ok"])
            self.assertTrue(saved["manual_review_required"])


if __name__ == "__main__":
    unittest.main()
