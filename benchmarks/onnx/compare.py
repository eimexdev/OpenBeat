"""Generated pulse probes, compared in fresh processes on Linux."""

import argparse
import math
import time
from statistics import median

import numpy as np


def pulse(duration):
    x = np.zeros(round(duration * 22050), dtype=np.float32)
    rng = np.random.default_rng(40)
    u = np.arange(1600) / 22050
    for i, t in enumerate(np.arange(0.2, duration - 0.08, 0.5)):
        y = np.sin(2 * np.pi * 70 * u) if i % 2 == 0 else rng.normal(0, 0.3, len(u))
        j = round(t * 22050)
        x[j : j + len(u)] = y * np.exp(-40 * u)
    return x


def torch_model(size):
    import torch
    from beat_this.inference import Audio2Beats, split_predict_aggregate

    class Balanced(Audio2Beats):
        @torch.inference_mode()
        def spect2frames(self, spect):
            parts = math.ceil(len(spect) / size)
            preds = split_predict_aggregate(
                spect, math.ceil(len(spect) / parts) + 12, 6, "keep_first", self.model
            )
            return preds["beat"], preds["downbeat"]

    return Balanced("small0")


def main():
    import resource

    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=["parity", "torch", "ort"])
    parser.add_argument("path")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--size", type=int, default=800)
    args = parser.parse_args()
    start = time.perf_counter()
    if args.engine in ("parity", "ort"):
        from openbeat.ort_beats import OrtBeats

        engine = OrtBeats(args.path, threads=args.threads, chunk_size=args.size)
    else:
        engine = torch_model(args.size)
    setup = time.perf_counter() - start
    if args.engine == "parity":
        ref = torch_model(args.size)
        for duration in (1, 8.65, 15.98, 16, 16.02, 32, 45):
            x = pulse(duration)
            spec = ref.signal2spect(x, 22050)
            target = ref.spect2frames(spec)
            test = engine.logits(x)
            err = np.max(np.abs(np.stack(test) - np.stack([t.numpy() for t in target])))
            expected = ref.frames2beats(*target)
            actual = engine(x)
            print(duration, err, len(actual[0]), len(actual[1]), flush=True)
            for a, b in zip(expected, actual):
                np.testing.assert_array_equal(a, b)
            assert err < 0.002
        return
    for duration in (15, 45, 180):
        signal = pulse(duration)
        times = []
        for _ in range(4):
            start = time.perf_counter()
            pred = engine(signal, 22050)
            times.append(time.perf_counter() - start)
        print(
            args.engine,
            args.threads,
            args.size,
            duration,
            round(setup, 4),
            round(times[0], 4),
            round(median(times[1:]), 4),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            len(pred[0]),
            flush=True,
        )


if __name__ == "__main__":
    main()
