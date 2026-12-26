import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from openbeat.analysis import ANALYSIS_TARGET_SR, AudioInputError, load_audio
from openbeat.streaming import iter_audio
from scripts.smoke_test_runtime import write_test_media


class StreamingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def check_audio(self, path):
        expected, _ = load_audio(str(path), ANALYSIS_TARGET_SR)
        blocks = list(iter_audio(path, 0.2))
        for i, block in enumerate(blocks):
            self.assertEqual(block.dtype, np.float32)
            self.assertTrue(block.flags.c_contiguous)
            self.assertEqual(len(block), min(len(expected) - i * 4410, 4410))
        np.testing.assert_allclose(np.concatenate(blocks), expected, atol=2e-6)

    def test_soundfile(self):
        audio = np.random.default_rng(0).uniform(-1, 1, (100001, 2))
        for sr in (16000, 22050, 44100, 48000):
            with self.subTest(sr=sr):
                path = self.root / "a.wav"
                sf.write(path, audio, sr)
                self.check_audio(path)

    def test_mp3_across_decoder_blocks(self):
        path = self.root / "long.mp3"
        signal = np.random.default_rng(0).uniform(-0.3, 0.3, (441000, 2))
        sf.write(path, signal, 44100)
        expected, _ = load_audio(str(path), ANALYSIS_TARGET_SR)
        np.testing.assert_allclose(
            np.concatenate(list(iter_audio(path, 1))), expected, atol=1e-5
        )

    def test_exact_multiple_and_fallback(self):
        path = self.root / "a.wav"
        sf.write(path, np.arange(44100, dtype=np.float32) / 44100, 22050)
        self.assertEqual([len(b) for b in iter_audio(path, 1)], [22050, 22050])
        with patch.object(sf, "SoundFile", side_effect=sf.LibsndfileError(1)):
            self.check_audio(path)

    def test_video_with_timestamp_gap(self):
        for filename, codec in (("a.mp4", "aac"), ("b.mov", "pcm_s16le")):
            with self.subTest(filename=filename):
                path = self.root / filename
                write_test_media(
                    path,
                    audio_codec=codec,
                    with_video=True,
                    audio_offset=2.25,
                    gap=(8, 9),
                )
                self.check_audio(path)
                first = next(iter_audio(path, 3))
                self.assertAlmostEqual(
                    np.argmax(np.abs(first) > 0.05) / 22050, 2.45, delta=0.01
                )

    def test_invalid_input(self):
        path = self.root / "empty.wav"
        with self.assertRaises(ValueError):
            next(iter_audio(path, 0))
        with self.assertRaisesRegex(AudioInputError, "not found"):
            next(iter_audio(path))
        sf.write(path, [], 22050)
        with self.assertRaisesRegex(AudioInputError, "No audio samples"):
            next(iter_audio(path))
