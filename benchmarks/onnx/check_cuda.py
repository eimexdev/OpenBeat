"""Check CPU and GPU peak parity and time warm calls on the same machine."""

import sys
from statistics import median
from time import perf_counter

import numpy as np
from compare import pulse

from openbeat.ort_beats import OrtBeats


def main(path):
    cpu = OrtBeats(path, chunk_size=1100, device="cpu")
    gpu = OrtBeats(path, chunk_size=1100, device="cuda")
    durations = (1, 8.65, 15.98, 16, 16.02, 21.98, 22, 22.02, 32, 43.98, 44, 44.02, 45)
    for duration in durations:
        signal = pulse(duration)
        expected, actual = np.stack(cpu.logits(signal)), np.stack(gpu.logits(signal))
        print(duration, "max absolute logit error", np.max(np.abs(expected - actual)))
        np.testing.assert_allclose(actual, expected, atol=0.002, rtol=0)
        for left, right in zip(cpu(signal), gpu(signal)):
            np.testing.assert_array_equal(left, right)
    for backend in (cpu, gpu):
        times = []
        for _ in range(9):
            start = perf_counter()
            backend(signal)
            times.append(perf_counter() - start)
        print(backend.device, "45 s warm median (ms)", round(median(times) * 1000, 2))


if __name__ == "__main__":
    main(sys.argv[1])
