"""Optional GPU spectral flux for Pulse. Only the two onset curves come back."""

import sys
from contextlib import redirect_stdout

import numpy as np

from openbeat.analysis import AudioInputError


def _flux(xp, frames, window, split):
    # Release the complex spectrum before allocating the log and difference arrays.
    mag = xp.abs(xp.fft.rfft(frames * window, axis=-1))
    mag = xp.log1p(mag * 10.0)
    diff = xp.maximum(mag[2:] - mag[:-2], 0.0)
    return xp.stack([diff[:, :split].mean(axis=1), diff.mean(axis=1)])


def _metal():
    import mlx.core as mx

    if not mx.metal.is_available():
        raise RuntimeError("Metal is unavailable")

    def compute(samples, window, hop, split):
        count = 1 + (len(samples) - len(window)) // hop
        with mx.stream(mx.gpu):
            frames = mx.as_strided(
                mx.array(samples), shape=(count, len(window)), strides=(hop, 1)
            )
            return np.array(_flux(mx, frames, mx.array(window), split))

    return compute


def _cuda():
    import cupy as cp

    if cp.cuda.runtime.getDeviceCount() < 1:
        raise RuntimeError("No CUDA device found")

    def compute(samples, window, hop, split):
        data = cp.asarray(samples)
        count = 1 + (len(samples) - len(window)) // hop
        # CuPy takes strides in bytes. MLX above takes them in elements.
        frames = cp.lib.stride_tricks.as_strided(
            data,
            shape=(count, len(window)),
            strides=(hop * data.itemsize, data.itemsize),
        )
        return cp.asnumpy(_flux(cp, frames, cp.asarray(window), split))

    return compute


def get_backend(device):
    """Initialize once per detector. Never silently change an explicit device."""
    factory = {"metal": _metal, "cuda": _cuda}[device]
    try:
        with redirect_stdout(sys.stderr):
            compute = factory()
    except Exception as exc:
        raise AudioInputError(
            f"Pulse {device} initialization failed: {exc}. "
            f"Install the pulse-{device} extra on supported hardware or use --device cpu."
        ) from exc

    def run(samples, window, hop, split):
        try:
            return compute(np.ascontiguousarray(samples), window, hop, split)
        except Exception as exc:
            raise AudioInputError(f"Pulse {device} analysis failed: {exc}") from exc

    return run
