import unittest

from benchmark_alignment import evaluate


class BenchmarkTests(unittest.TestCase):
    def test_boundary_statistics(self):
        expected = [(0.1, 0.5, "hello"), (0.6, 1.0, "world")]
        generated = [(0.12, 0.48, "hello"), (0.8, 1.1, "world")]
        report = evaluate(generated, expected)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["failed_words"], 1)
        self.assertEqual(report["max_absolute_boundary_error_ms"], 200)
        self.assertEqual(report["mean_absolute_boundary_error_ms"], 85)
        self.assertEqual(report["within_tolerance_word_percent"], 50)
        self.assertFalse(report["reference_provenance_verified"])

    def test_exact_match(self):
        words = [(0.1, 0.5, "안녕"), (0.6, 1, "세계")]
        self.assertEqual(evaluate(words, words)["status"], "PASS_AGAINST_REFERENCE")

    def test_text_mismatch(self):
        self.assertEqual(evaluate([(0, 1, "a")], [(0, 1, "b")])["status"], "TEXT_MISMATCH")


if __name__ == "__main__":
    unittest.main()
