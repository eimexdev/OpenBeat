import unittest

import numpy as np

from openbeat.engines import track
from openbeat.pulse import detect

SR = 22050


def clicks(times, seconds):
    samples = np.zeros(seconds * SR, dtype=np.float32)
    t = np.arange(round(SR * 0.03)) / SR
    burst = np.sin(2 * np.pi * 1800 * t) * np.exp(-50 * t)
    for time in times:
        start = round(time * SR)
        samples[start : start + len(t)] = burst[: len(samples) - start]
    return samples


class PulseTests(unittest.TestCase):
    def test_raw_clicks_stay_inside_active_passage(self):
        expected = np.arange(5.2, 11, 0.5)
        np.testing.assert_allclose(detect(clicks(expected, 16)), expected, atol=0.001)

    def test_breaks_are_not_filled(self):
        expected = np.r_[0.2:5:0.5, 8.2:15:0.5]
        np.testing.assert_allclose(detect(clicks(expected, 16)), expected, atol=0.001)

    def test_rejects_sparse_or_erratic_stingers(self):
        for times in ([0.2, 0.7, 1.2], [1, 3, 5, 7], [0.2, 0.7, 1.5, 1.9, 2.6]):
            with self.subTest(times=times):
                self.assertEqual(detect(clicks(times, 12)), [])

    def test_steady_noise_and_amplitude_ramp(self):
        noise = np.random.default_rng(34).normal(0, 0.1, SR * 10).astype(np.float32)
        self.assertEqual(detect(noise), [])
        noise *= np.linspace(0.05, 1, len(noise), dtype=np.float32)
        self.assertEqual(detect(noise), [])

    def test_tempo_changes_around_block_boundaries(self):
        # Change tempo in the middle of a block, then exactly at a boundary.
        # A click exactly at 45 seconds must be returned once.
        expected = np.r_[0.2:25:1.0, 25:45:0.5, 45 : 90 : 1 / 3, 90:96:0.75]
        samples = clicks(expected, 96)
        beats, duration = track(np.split(samples, [45 * SR, 90 * SR]), detect)
        self.assertEqual(duration, 96)
        np.testing.assert_allclose(beats, expected, atol=0.001)

    def test_continuous_decay_uses_spectral_path_across_seam(self):
        # Above the isolated-hit threshold for more than 90 ms per beat.
        t = np.arange(SR) / SR
        envelope = np.exp(-55 * ((t - 0.2) % 0.5))
        cycle = (np.sin(2 * np.pi * 1800 * t) * envelope).astype(np.float32)
        beats, duration = track([np.tile(cycle, 45), np.tile(cycle, 5)], detect)
        np.testing.assert_allclose(beats, np.arange(0.2, duration, 0.5), atol=0.025)

    def test_nonfinite_values_and_stereo_rejected(self):
        with self.assertRaises(ValueError):
            detect(np.full(SR, np.nan))
        with self.assertRaises(ValueError):
            detect(np.zeros((SR, 2)))
