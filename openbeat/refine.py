"""Local onset alignment for beat times in seconds. Only NumPy required."""

import numpy as np


def attacks(x, times, sr=22050, radius=0.055):
    """Find likely broadband or high-frequency attacks near proposed events."""
    times = np.asarray(times, dtype=float)
    if not len(times) or not len(x):
        return times.copy()
    hop = round(0.002 * sr)
    n = round(radius * sr / hop)
    rel = np.arange(-n, n + 1)
    width = 3 * hop
    offsets = np.arange(-n * hop - width, n * hop + width + 1)
    out = []
    for start in range(0, len(times), 128):
        chunk = times[start : start + 128]
        frames = np.rint(chunk * sr).astype(int)[:, None] + offsets
        buf = x[np.clip(frames, 0, len(x) - 1)]

        # Broadband and pre-emphasized energy summed across 6 ms before and after.
        def flux(y):
            cum = np.cumsum(y * y, axis=1, dtype=float)[:, ::hop]
            energy = cum[:, 3:] - cum[:, :-3]
            energy /= energy.max(axis=1, keepdims=True) + 1e-10
            level = np.log1p(energy * 100)
            return level[:, 3:] - level[:, :-3]

        score = flux(buf) + flux(np.diff(buf, axis=1, prepend=buf[:, :1]))
        score *= np.exp(-0.5 * (rel * hop / (0.028 * sr)) ** 2)
        delta = np.where(score.max(axis=1) > 0, rel[score.argmax(axis=1)], 0)
        out.extend(chunk + delta * hop / sr)
    return np.array(out)


def regularize(times):
    """Fit a phase and period only when the detected sequence is stationary."""
    if len(times) < 6:
        return times
    delta = np.diff(times)
    period = np.median(delta)
    if period <= 0:
        return times
    i = np.r_[0, np.cumsum(np.maximum(1, np.rint(delta / period)))]
    period, phase = np.polyfit(i, times, 1)
    line = period * i + phase
    return line if np.quantile(abs(times - line), 0.9) < 0.035 else times


def correct(x, beats, sr=22050):
    """Refine beat times on mono audio."""
    beats = np.asarray(beats, dtype=float)
    if not len(x) or not len(beats):
        return beats.copy()
    aligned = attacks(x, beats, sr)
    adjusted = regularize(beats + 0.75 * (aligned - beats)) - 0.005
    adjusted = np.clip(adjusted, 0, (len(x) - 1) / sr)
    if np.any(np.diff(adjusted) <= 0):
        return beats.copy()
    return adjusted
