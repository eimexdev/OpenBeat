"""Shape, seam and postprocessing tests that require neither model nor weights."""

import unittest
from unittest.mock import Mock

import numpy as np

from openbeat.ort_beats import OrtBeats, _peaks


class RuntimeTests(unittest.TestCase):
    def test_tied_peaks(self):
        np.testing.assert_array_equal(
            _peaks(np.array([1.0, 1.0, 0.0, -1.0, 0.0, 2.0])), [0.01, 0.10]
        )
        self.assertEqual(_peaks(np.zeros(5)).size, 0)

    def test_seams(self):
        backend = OrtBeats.__new__(OrtBeats)
        backend.chunk_size = 800
        backend.session = Mock()

        def identity(outputs, inputs):
            self.assertEqual(outputs, ["beat", "downbeat"])
            mel = inputs["mel"]
            self.assertLessEqual(mel.shape[1], 812)
            return mel[:, :, 0], mel[:, :, 1]

        backend.session.run.side_effect = identity
        for n in (1, 799, 800, 801, 1600, 1601, 9001):
            t = np.arange(n, dtype=np.float32)
            backend._spectrogram = Mock(return_value=np.stack([t, -t], axis=1))
            b, d = backend.logits([0])
            np.testing.assert_array_equal(b, t)
            np.testing.assert_array_equal(d, -t)

    def test_downbeats_snap_and_merge(self):
        backend = OrtBeats.__new__(OrtBeats)
        beat = np.zeros(21)
        down = np.zeros(21)
        beat[[5, 16]] = 1
        down[[3, 8, 18]] = 1
        backend.logits = Mock(return_value=(beat, down))
        b, d = backend([0])
        np.testing.assert_array_equal(b, [0.10, 0.32])
        np.testing.assert_array_equal(d, b)


if __name__ == "__main__":
    unittest.main()
