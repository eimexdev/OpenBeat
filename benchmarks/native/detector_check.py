"""Time complete detector paths and verify that marker timestamps agree."""

from statistics import median
from time import perf_counter

import numpy as np
from fast import detect_fast
from patched import detect_fast as modified

from probes import probes


def run():
    modes = [("base", 128), ("chunk", 128), ("blood-window", 512)]
    times = {mode: [] for mode in modes}
    failures = {mode: [] for mode in modes}
    n = 0
    for i, (case, bpm, x, _) in enumerate(probes()):
        x = x.astype(np.float32)
        if not i:
            for mode, block in modes:
                modified(x, mode=mode, block=block)
        results = {}
        for key in modes[i % 3 :] + modes[: i % 3]:
            start = perf_counter()
            results[key] = (
                detect_fast(x)
                if key[0] == "base"
                else modified(x, mode=key[0], block=key[1])
            )
            times[key].append((perf_counter() - start) * 1000)
        ref = results[modes[0]]
        n += len(ref)
        for key in modes:
            if not np.array_equal(ref, results[key]):
                failures[key].append((case, bpm))
    print("cases", i + 1, "markers", n)
    for key in modes:
        print(
            key,
            "median_ms",
            round(median(times[key]), 3),
            "changed_cases",
            failures[key],
        )
    assert not failures[modes[1]]


if __name__ == "__main__":
    run()
