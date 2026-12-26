"""Experimental steady pulse detector. Takes mono samples, never reads labels."""

import numpy as np
from scipy.fft import rfft
from scipy.ndimage import gaussian_filter1d
from scipy.signal import correlate, find_peaks


def detect_fast(samples, sr=22050):
    size, hop = 1024, 128
    rate = sr / hop
    if len(samples) < sr or np.max(np.abs(samples)) < 1e-6:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(samples, size)[::hop]
    window = np.hanning(size).astype(np.float32)
    # Compress spectral changes and give the kick region a separate vote.
    mag = np.log1p(10 * np.abs(rfft(frames * window, axis=-1)))
    delta = np.maximum(0, mag[2:] - mag[:-2])
    bass = delta[:, :10].mean(axis=1)
    total = delta.mean(axis=1)
    curve = total / (total.mean() + 1e-8) + 0.5 * bass / (bass.mean() + 1e-8)
    curve = gaussian_filter1d(np.maximum(curve - np.median(curve), 0), 1.3)
    ac = correlate(curve, curve, mode="full", method="fft")[len(curve) - 1 :]
    if ac[0] <= 0:
        return []
    ac /= ac[0]
    periods = np.arange(rate * 60 / 200, rate * 60 / 58, 0.1)

    def at(k):
        return np.interp(periods * k, np.arange(len(ac)), ac, right=0)

    score = at(1) + 0.65 * at(2) + 0.3 * at(3) + 0.45 * at(4)
    score *= np.exp(-0.5 * (np.log2(periods / (rate * 0.5)) / 0.7) ** 2)
    if score.max() < 0.18:
        return []
    period = periods[score.argmax()]
    # Fold onset energy onto each possible phase, then refine against nearby attacks.
    positions = np.arange(len(curve))
    bins = round(period)
    folded = np.bincount(
        np.rint(positions * bins / period).astype(int) % bins,
        weights=curve,
        minlength=bins,
    )
    phase = gaussian_filter1d(folded, 2, mode="wrap").argmax() * period / bins
    grid = np.arange(phase, len(curve), period)
    peaks = find_peaks(curve, distance=4)[0]
    refined = []
    for t in grid:
        near = peaks[np.abs(peaks - t) < min(0.19 * period, 0.09 * rate)]
        if len(near):
            t = near[np.argmax(curve[near] * np.exp(-0.5 * ((near - t) / 6) ** 2))]
        refined.append((t + size / (2 * hop)) / rate)
    return refined
