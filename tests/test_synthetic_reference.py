import unittest
from synthetic_reference import active_bounds


class SyntheticReferenceTests(unittest.TestCase):
    def test_sample_activity(self):
        # 1 kHz sample clock: each activity block spans five samples.
        samples = [0] * 10 + [2000] * 15 + [0] * 10
        self.assertEqual(active_bounds(samples, 1000), (10, 25))

    def test_silence_rejected(self):
        with self.assertRaises(ValueError):
            active_bounds([0] * 100, 1000)


if __name__ == "__main__":
    unittest.main()
