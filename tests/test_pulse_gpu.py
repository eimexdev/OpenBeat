"""Exercise GPU routing and the shared math without requiring GPU drivers in CI."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from openbeat import cli, pulse, pulse_gpu
from openbeat.analysis import AudioInputError
from openbeat.engines import SR, Detector


def reference(samples, window, hop, split):
    frames = np.lib.stride_tricks.sliding_window_view(samples, len(window))[::hop]
    return pulse_gpu._flux(np, frames, window, split)


def beat_train():
    t = np.arange(SR) / SR
    wave = np.sin(2 * np.pi * 1800 * t) * np.exp(-55 * ((t - 0.2) % 0.5))
    return np.tile(wave, 8).astype(np.float32)


class PulseGPU(unittest.TestCase):
    def test_flux_matches_cpu_across_batch_edges(self):
        rng = np.random.default_rng(101)
        for count in (257, 258, 259, 1111):
            with self.subTest(count=count):
                data = rng.normal(size=512 + (count - 1) * 256 + 19).astype(np.float32)
                expected = pulse.onset(data, SR, 512, 256)
                actual = pulse.onset(data, SR, 512, 256, backend=reference)
                np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-6)

    def test_gpu_runs_on_each_block_with_one_backend(self):
        signal = beat_train()
        expected = pulse.detect(signal)
        self.assertEqual(len(expected), 16)
        for device in ("cuda", "metal"):
            impl = Mock(side_effect=reference)
            with patch.object(pulse_gpu, "_" + device, return_value=impl) as factory:
                detector = Detector("pulse", device=device)
                for _ in range(2):
                    self.assertEqual(expected, detector.detect(signal))
                factory.assert_called_once_with()
                self.assertEqual(impl.call_count, 2)

    def test_failed_device_and_kernel_raise_input_errors(self):
        for device in ("metal", "cuda"):
            detector = Detector("pulse", device=device)
            with (
                patch.object(
                    pulse_gpu, "_" + device, side_effect=ImportError("missing")
                ),
                self.assertRaisesRegex(AudioInputError, "pulse-" + device),
            ):
                detector.detect(beat_train())
            with (
                patch.object(
                    pulse_gpu,
                    "_" + device,
                    return_value=Mock(side_effect=RuntimeError("FFT error")),
                ),
                self.assertRaisesRegex(AudioInputError, "FFT error"),
            ):
                detector.detect(beat_train())

    def test_metal_is_pulse_only(self):
        with self.assertRaisesRegex(AudioInputError, "Unsupported device"):
            Detector("neural", device="metal")

    def test_device_cache_and_cli(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("openbeat.analysis.default_cache_dir", return_value=Path(temp)),
        ):
            audio = Path(temp) / "input.wav"
            sf.write(audio, beat_train(), SR, subtype="FLOAT")

            def run(*args):
                with (
                    patch.object(
                        sys, "argv", ["openbeat", *args, "--audio", str(audio)]
                    ),
                    contextlib.redirect_stdout(io.StringIO()) as output,
                ):
                    self.assertEqual(cli.main(), 0)
                    return json.loads(output.getvalue())

            with patch.object(pulse_gpu, "get_backend", return_value=reference) as load:
                cpu = run("analyze")
                self.assertEqual(run("analyze", "--device", "cpu"), cpu)
                self.assertEqual(len(list(Path(temp).glob("*.json"))), 1)
                load.assert_not_called()
                for device in ("metal", "cuda"):
                    self.assertEqual(run("analyze", "--device", device), cpu)
                    load.assert_called_once_with(device)
                    load.reset_mock()
                    result = run(
                        "click-track",
                        "--device",
                        device,
                        "--mode",
                        "raw",
                        "--output",
                        str(Path(temp) / "click.wav"),
                    )
                    self.assertEqual(result["tempo_bpm"], cpu["tempo_bpm"])
                    load.assert_not_called()
