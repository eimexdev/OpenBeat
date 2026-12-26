import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

from openbeat import cli, engines
from openbeat.analysis import AudioInputError
from scripts.smoke_test_runtime import test_signal as make_signal


class Engines(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "signal.wav"
        sf.write(self.path, make_signal(), 22050)
        cache = patch(
            "openbeat.analysis.default_cache_dir", return_value=self.root / "cache"
        )
        cache.start()
        self.addCleanup(cache.stop)

    def test_nonmusical(self):
        for data in (
            np.zeros(22050 * 4),
            np.random.default_rng(129).normal(0, 0.1, 22050 * 4),
        ):
            sf.write(self.path, data, 22050)
            with self.assertRaisesRegex(AudioInputError, "No reliable pulse"):
                engines.Detector("pulse").analyze(str(self.path))

    def test_batch(self):
        path = str(self.path)
        output = io.StringIO()
        with (
            patch(
                "sys.argv",
                [
                    "openbeat",
                    "analyze",
                    "--audio",
                    path,
                    "--engine",
                    "pulse",
                    "--also",
                    path,
                ],
            ),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(cli.main(), 0)
        a, b = json.loads(output.getvalue())
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["tempo_bpm"], 120, delta=1)
        self.assertGreater(len(a["raw_beats"]), 28)

    def test_neural_requires_model(self):
        with self.assertRaisesRegex(AudioInputError, "model"):
            engines.Detector("neural")

    def test_neural_cache_by_content(self):
        model = self.root / "model.onnx"
        model.write_bytes(b"test1")
        detector = engines.Detector("neural", str(model))
        with patch.object(
            detector, "detect", return_value=[0.19, 0.69, 1.19]
        ) as detect:
            result = detector.analyze(str(self.path))
            self.assertEqual(result, detector.analyze(str(self.path)))
            detect.assert_called_once()
        model.write_bytes(b"test2")
        other = engines.Detector("neural", str(model))
        with patch.object(other, "detect", return_value=[0.2, 0.7, 1.2]):
            self.assertNotEqual(result, other.analyze(str(self.path)))

    def test_overlap(self):
        a = make_signal()
        blocks = [a, a, a[:22050]]

        def predict(x):
            return np.arange(0.2, len(x) / 22050, 0.5)

        times, duration = engines.track(blocks, predict)
        self.assertEqual(duration, 33)
        np.testing.assert_allclose(times, np.arange(0.2, 33, 0.5))

    def test_tiny_tail_keeps_final_beat(self):
        data = make_signal()
        times, duration = engines.track(
            [data, data[:6615]], lambda x: np.arange(0.2, len(x) / 22050, 0.5)
        )
        self.assertAlmostEqual(duration, 16.3)
        self.assertAlmostEqual(times[-1], 16.2)

    def test_lua_batch_is_rejected(self):
        with (
            patch(
                "sys.argv",
                [
                    "openbeat",
                    "analyze",
                    "--audio",
                    "a",
                    "--also",
                    "b",
                    "--format",
                    "lua",
                ],
            ),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(cli.main(), 1)

    def run_command(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", ["openbeat", *map(str, args)]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            self.assertEqual(cli.main(), expected, err.getvalue())
        return err.getvalue() if expected else json.loads(out.getvalue())

    def test_no_overwriting_inputs(self):
        before = self.path.read_bytes()
        alias = self.root / "alias.wav"
        alias.hardlink_to(self.path)
        for command in ("analyze", "click-track"):
            for dest in (alias, self.path):
                message = self.run_command(
                    command, "--audio", self.path, "--output", dest, expected=1
                )
                self.assertIn("different", message)
        for args in (["--also", alias], ["--engine", "neural", "--model", alias]):
            message = self.run_command(
                "analyze",
                "--audio",
                self.root / "missing",
                *args,
                "--output",
                self.path,
                expected=1,
            )
            self.assertIn("different", message)
        self.assertEqual(self.path.read_bytes(), before)

    def test_default_click_uses_same_raw_events_as_analysis(self):
        result = self.run_command("analyze", "--audio", self.path)
        with patch(
            "openbeat.cli.render_click_track", return_value="click.wav"
        ) as render:
            self.run_command(
                "click-track",
                "--mode",
                "raw",
                "--audio",
                self.path,
                "--output",
                "click.wav",
            )
        render.assert_called_once_with(
            "click.wav", result["raw_beats"], result["duration_seconds"]
        )
        self.assertEqual(
            result["raw_beats"],
            engines.Detector("pulse").analyze(str(self.path)).raw_beats,
        )

    def test_bad_model_reports_input_error(self):
        model = self.root / "model.onnx"
        model.write_bytes(b"broken")
        with patch(
            "openbeat.ort_beats.OrtBeats", side_effect=ValueError("missing filter bank")
        ):
            err = self.run_command(
                "analyze",
                "--audio",
                self.path,
                "--engine",
                "neural",
                "--model",
                model,
                expected=1,
            )
        self.assertIn("missing filter bank", err)

    def test_truncated_cache_repaired(self):
        detector = engines.Detector("pulse")
        expected = detector.analyze(str(self.path))
        (dest,) = (self.root / "cache").glob("*.json")
        data = json.loads(dest.read_text())
        data["raw_beats"] = data["raw_beats"][:2]
        dest.write_text(json.dumps(data))
        self.assertEqual(expected, detector.analyze(str(self.path)))
        self.assertEqual(expected.raw_beats, json.loads(dest.read_text())["raw_beats"])

    def test_nonfinite_block(self):
        with self.assertRaisesRegex(AudioInputError, "non-finite"):
            engines.track([make_signal(), np.array([np.nan])], lambda x: [])

    def test_sparse_events_survive_but_silent_predictions_do_not(self):
        samples = np.zeros(45 * 22050, dtype=np.float32)
        samples[[22050, 44100]] = 1
        times, _ = engines.track([samples], lambda x: [1, 2, 3, 4])
        self.assertEqual(times, [1, 2])
