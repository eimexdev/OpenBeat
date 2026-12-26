import unittest

from scoring import match, metrics


class Scoring(unittest.TestCase):
    def test_unique_pairs(self):
        self.assertEqual(len(match([1, 1.05], [1.02], 0.07)), 1)
        self.assertEqual(metrics([1], [1, 1.01])["f70"], 0.66667)
        self.assertEqual(metrics([1], [])["f70"], 0)
        self.assertEqual(metrics([], [1]), {})

    def test_frames(self):
        result = metrics([1], [1.03])
        self.assertEqual(result["f70"], 1)
        self.assertEqual(result["f20"], 0)
        self.assertEqual(result["frame30"], 0)
        self.assertEqual(result["within30"], 1)
        self.assertEqual(result["within60"], 0)
