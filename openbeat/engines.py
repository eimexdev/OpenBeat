"""Bounded-memory detectors for the analysis CLI."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from openbeat import analysis
from openbeat.analysis import ANALYSIS_TARGET_SR as SR
from openbeat.analysis import AudioInputError, BeatAnalysis
from openbeat.streaming import iter_audio

BLOCK_SECONDS = 45
CONTEXT = 2 * SR
WINDOW = 1100


def _active(signal: np.ndarray) -> bool:
    """Reject silence and stationary noise before asking a model to find a pulse."""
    width = 441
    samples = signal[: len(signal) // width * width].reshape(-1, width)
    if len(samples) < 25:
        return False
    energy = np.einsum("ij,ij->i", samples, samples) / width
    low, high = np.percentile(energy, [5, 99])
    if low == 0:
        high = energy.max()
    return bool(high > 1e-12 and high > 1.5 * low)


def track(blocks, detect):
    """Own the center of each overlapping window. Keep position in integer samples."""

    def validated(source):
        for block in source:
            if not np.isfinite(block).all():
                raise AudioInputError("Audio contains non-finite samples.")
            yield block

    blocks = validated(blocks)
    current = next(blocks, None)
    previous = np.empty(0, dtype=np.float32)
    position = 0
    beats = []
    while current is not None:
        following = next(blocks, None)
        # The decoder only yields a short block at EOF. Fold tiny tails into
        # the previous pass so the activity check has enough audio to work on.
        if following is not None and len(following) < CONTEXT:
            current = np.concatenate((current, following))
            following = None
        right = following[:CONTEXT] if following is not None else current[:0]
        if _active(current):
            signal = np.concatenate((previous, current, right))
            for time in detect(signal):
                local = round(float(time) * SR) - len(previous)
                if 0 <= local < len(current):
                    # Do not extrapolate raw events into digital silence or container gaps.
                    center = local + len(previous)
                    radius = SR // 10
                    if not np.any(signal[max(0, center - radius) : center + radius]):
                        continue
                    t = (position + local) / SR
                    if not beats or t - beats[-1] >= 0.12:
                        beats.append(t)
        position += len(current)
        previous = current[-CONTEXT:].copy()
        current = following
    return beats, position / SR


class Detector:
    """Load the chosen backend lazily and reuse it across files."""

    def __init__(self, engine: str, model: str | None = None, *, device: str = "auto"):
        if engine not in ("pulse", "neural"):
            raise ValueError(f"Unknown detector: {engine}")
        if device not in ("auto", "cpu", "cuda", "metal") or (
            engine == "neural" and device == "metal"
        ):
            raise AudioInputError(f"Unsupported device for {engine}: {device}")
        if engine == "pulse" and device == "cpu":
            device = (
                "auto"  # Pulse auto and cpu share the same implementation and cache.
            )
        self.engine = engine
        self.device = device
        self.model = Path(model).expanduser() if model else None
        self.backend = None
        self.version = f"{engine}-v2-{WINDOW}-{device}"
        if engine == "neural":
            if not self.model:
                raise AudioInputError("Neural analysis requires --model PATH.")
            try:
                with self.model.open("rb") as f:
                    self.version += "-" + hashlib.file_digest(f, "sha256").hexdigest()
            except OSError as exc:
                raise AudioInputError(f"Cannot read model {self.model}: {exc}") from exc

    def detect(self, signal):
        if self.backend is None:
            if self.engine == "pulse":
                from openbeat.pulse import detect

                if self.device == "auto":
                    self.backend = detect
                else:
                    from functools import partial

                    from openbeat.pulse_gpu import get_backend

                    self.backend = partial(detect, backend=get_backend(self.device))
            else:
                from openbeat.ort_beats import OrtBeats

                try:
                    self.backend = OrtBeats(
                        self.model, chunk_size=WINDOW, device=self.device
                    )
                except ImportError as exc:
                    raise AudioInputError(
                        "Neural analysis requires a source install with the neural or cuda extra."
                    ) from exc
                except Exception as exc:
                    raise AudioInputError(
                        f"Could not load OpenBeat ONNX model: {exc}"
                    ) from exc
        if self.engine == "neural":
            from openbeat.refine import correct

            try:
                beats, _ = self.backend(signal)
            except Exception as exc:
                raise AudioInputError(f"Neural inference failed: {exc}") from exc
            return correct(signal, beats)
        return self.backend(signal)

    def analyze(self, path: str) -> BeatAnalysis:
        return analysis.cached_analysis(path, self._compute, version=self.version)

    def _compute(self, source: str) -> BeatAnalysis:
        times, duration = track(iter_audio(source, BLOCK_SECONDS), self.detect)
        if len(times) < 3:
            raise AudioInputError(f"No reliable pulse detected in {source}")
        tempo, phase = analysis.estimate_grid(times)
        return BeatAnalysis(
            source,
            duration,
            SR,
            times,
            tempo,
            phase,
            analysis.quantized_beats(tempo, phase, duration),
        )
