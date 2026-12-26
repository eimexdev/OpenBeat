"""Low-memory pulse tracking on mono samples."""

import numpy as np
from numpy.fft import irfft, rfft

# Pair the candidate pulse with its subdivisions and repeats.
HARMONICS = ((1, 0.8), (2, 1.0), (4, 0.7), (8, 0.3), (0.5, 0.75), (0.25, 0.45))


def onset(x, sr, size=1024, hop=128, *, backend=None):
    # Batch FFTs to bound the largest spectral workspace.
    win = np.hanning(size).astype(np.float32)
    split = max(1, round(size * 210 / sr))
    if backend is not None:
        curves = backend(x, win, hop, split)
        return curves / (curves.mean(axis=1, keepdims=True) + 1e-7)
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::hop]
    bass = []
    full = []
    for i in range(0, len(frames) - 2, 256):
        a = np.abs(rfft(frames[i : i + 258] * win))
        np.log1p(a * 10, out=a)
        diff = np.maximum(a[2:] - a[:-2], 0)
        bass.append(diff[:, :split].mean(axis=1))
        full.append(diff.mean(axis=1))
    bass = np.concatenate(bass)
    full = np.concatenate(full)
    return np.stack([v / (v.mean() + 1e-7) for v in (bass, full)])


def score_period(c, rate, prior, width, weights=HARMONICS):
    n = 1 << (2 * len(c) - 1).bit_length()
    f = rfft(c, n=n)
    ac = irfft(f.real**2 + f.imag**2, n=n)[: len(c)]
    if ac[0] <= 1.0e-6:
        return None
    ac /= ac[0]
    p = np.arange(rate * 60 / 200, rate * 60 / 58, 0.13)
    score = np.zeros_like(p)
    for k, w in weights:
        score += w * np.interp(p * k, np.arange(len(ac)), ac, right=0)
    score *= np.exp(-0.5 * (np.log2(p / (rate * 60 / prior)) / width) ** 2)
    if score.max() < 0.19:
        return None
    return p[score.argmax()]


def align(curve, p, stiffness):
    # Optimize beat phase as a path through a stack of period-length rows.
    # Neighboring rows overlap by a period so phase can drift continuously.
    bins = round(p)
    width = max(2, round(p * 0.22))
    rows = np.arange(int(np.ceil(len(curve) / p)))
    shifts = np.arange(-bins // 2, 2 * bins - bins // 2)
    centers = np.rint(rows * p).astype(int)
    pos = centers[:, None] + shifts[None, :]
    lattice = np.interp(pos, np.arange(len(curve)), curve, left=0, right=0)
    lattice /= max(1e-6, np.percentile(curve, 98))
    lattice[0, shifts < 0] = -np.inf
    lattice[0, shifts >= bins] = -np.inf
    back = np.empty(lattice.shape, dtype=np.int16)
    cost = stiffness * (np.arange(-width, width + 1) / p) ** 2
    for i in range(1, len(lattice)):
        prev = np.pad(lattice[i - 1], width, constant_values=-np.inf)
        options = np.lib.stride_tricks.sliding_window_view(prev, len(cost)) - cost
        best = options.argmax(axis=1)
        lattice[i] += options[np.arange(len(best)), best]
        back[i] = best - width
    j = lattice[-1].argmax()
    path = []
    for i in range(len(rows) - 1, -1, -1):
        t = pos[i, j]
        if 0 <= t < len(curve):
            path.append(t)
        if i:
            j += back[i, j]
    return np.asarray(path[::-1])


def estimate(
    features,
    rate,
    bass_weight=0.5,
    prior=114,
    width=0.45,
    stiffness=45,
    offset=0.009,
    weights=HARMONICS,
):
    bass, total = features
    c = total + bass_weight * bass
    sigma = rate * 0.008
    radius = round(4 * sigma)
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    padded = np.pad(np.maximum(c - np.median(c), 0), radius, mode="symmetric")
    c = np.convolve(padded, kernel / kernel.sum(), mode="valid").astype(np.float32)
    p = score_period(c, rate, prior, width, weights)
    if p is None:
        return []
    return (align(c, p, stiffness) / rate + offset).tolist()


def _isolated_attacks(magnitude, peak, sr):
    """Return events for sparse click trains, or None for general audio.

    A tempo prior tends to double slow clicks and halve fast ones. A single
    fitted period also invents events during breaks. Trust the attacks only
    when the sound consists of short, separated impulses at a regular pace.
    """
    active = magnitude > peak * 0.001
    if np.count_nonzero(active) > len(active) / 5:
        return None

    # Merge brief dips within each hit, including zero crossings.
    indices = np.flatnonzero(active)
    boundaries = np.flatnonzero(np.diff(indices) > sr * 0.05)
    starts = indices[np.r_[0, boundaries + 1]]
    ends = indices[np.r_[boundaries, len(indices) - 1]]
    if np.max(ends - starts) > sr * 0.09:
        return None
    if len(starts) < 4:
        return []

    # Allow breaks or abrupt tempo changes in an otherwise steady train.
    # Dense subdivisions still need the regular tempo and phase search.
    intervals = np.diff(starts) / sr
    if np.mean(intervals < 0.28) > 0.2:
        return None
    if (
        np.mean(intervals > 1.1) > 0.2
        or np.mean(np.abs(np.diff(intervals)) < 0.04) < 0.75
    ):
        return []
    return (starts / sr).tolist()


def detect(samples, sr=22050, *, backend=None):
    """Return beat locations in seconds for mono audio.

    Tuned for 22050 Hz. Unsupported sources should be downmixed upstream.
    """
    x = np.asarray(samples, dtype=np.float32)
    if x.ndim != 1 or sr <= 0:
        raise ValueError("Expected mono audio and a positive sample rate")
    if len(x) < sr:
        return []
    if sr != 22050:
        import soxr

        x = soxr.resample(x, sr, 22050)
    if not np.all(np.isfinite(x)):
        raise ValueError("Audio contains non-finite samples")
    magnitude = np.abs(x)
    peak = magnitude.max()
    if peak < 1e-6:
        return []
    isolated = _isolated_attacks(magnitude, peak, 22050)
    if isolated is not None:
        return isolated
    features = onset(x, 22050, 512, 256, backend=backend)
    # Stationary noise has little variation in normalized spectral flux.
    bass, total = features
    if np.std(total + 0.5 * bass) < 0.6:
        return []
    return estimate(features, 22050 / 256, 0.5, 118, 0.6, 12, 512 / 22050)
