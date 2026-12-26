"""Steady-state wall clock and peak memory. No recorded music is used."""

import resource
import sys
from statistics import median
from time import perf_counter

import numpy as np
from features import features


def probe(n, seed=13):
    x = np.random.default_rng(seed).standard_normal(n, dtype=np.float32)
    x *= 0.035
    x[::10000] += 0.8
    return x


if __name__ == "__main__":
    modes = [
        "base",
        "chunk",
        "blood",
        "blood-window",
        "chunk-fftw",
        "blood-fftw",
        "blood-window-fftw",
    ]
    if len(sys.argv) > 1:
        x = probe(int(sys.argv[2]) * 22050)
        t = perf_counter()
        features(x, sys.argv[1], int(sys.argv[3]))
        print(
            sys.argv[1:],
            round(perf_counter() - t, 4),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
        raise SystemExit
    maxima = {m: 0 for m in modes}
    for n in (
        1280,
        1300,
        22050,
        22050 * 24,
        128 * (127 + 7),
        128 * (128 + 7),
        128 * (129 + 7),
    ):
        x = probe(n)
        ref = features(x, "base")
        for m in modes:
            for a, b in zip(ref, features(x, m), strict=True):
                np.testing.assert_allclose(a, b, rtol=1e-4, atol=1e-6)
                maxima[m] = max(maxima[m], float(np.max(np.abs(a - b))))
    print("max feature errors", maxima, flush=True)
    for seconds in (24, 180):
        x = probe(seconds * 22050)
        params = [
            (mode, block)
            for mode in modes
            for block in ([128] if mode == "base" else [32, 128, 512])
        ]
        trials = {p: [] for p in params}
        for i in range(6):
            for m, b in params[i * 3 :] + params[: i * 3]:
                start = perf_counter()
                features(x, m, b)
                if i:
                    trials[m, b].append((perf_counter() - start) * 1000)
        for p, v in trials.items():
            print(seconds, *p, round(median(v), 3), flush=True)
