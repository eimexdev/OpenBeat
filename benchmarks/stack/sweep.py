"""Evaluate ONNX window lengths on the same real recordings as the baseline."""

import argparse
import csv
import math
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import soundfile as sf
import soxr
from scoring import metrics, piano

from openbeat.ort_beats import OrtBeats


def corpus():
    for group in ("loops", "ishizaka"):
        root = Path("music") / group
        mf = "manifest" if group == "ishizaka" else "loops"
        with Path(f"benchmarks/real/{mf}.csv").open() as f:
            rows = list(csv.DictReader(f))
        for idx, row in enumerate(rows):
            key = row["id"]
            file = root / f"{key}.wav"
            if group == "loops":
                duration = float(row["seconds"])
                repeats = math.ceil(12 / duration)
                x, sr = sf.read(file, dtype="float32", always_2d=True)
                x = np.tile(x.mean(axis=1), repeats)
                ref = np.arange(
                    0, duration * repeats - 0.001, duration / int(row["beats"])
                )
            else:
                x, sr = sf.read(file, frames=45 * 44100, dtype="float32")
                ref = piano(file.with_suffix(".csv"))[0][0]
            yield group, key, idx, soxr.resample(x, sr, 22050), ref


def main():
    p = argparse.ArgumentParser()
    p.add_argument("model")
    p.add_argument("sizes", type=int, nargs="+")
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--split", choices=["tune", "check", "all"], default="all")
    args = p.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        ["set", "id", "size", "split", "wall", "f70", "f20", "within30", "frame30"]
    )
    for size in args.sizes:
        engine = OrtBeats(args.model, threads=args.threads, chunk_size=size)
        engine(np.zeros(22050 * 5, dtype=np.float32), 22050)
        for group, key, idx, x, ref in corpus():
            split = "check" if idx % 3 == 0 else "tune"
            if args.split not in ("all", split):
                continue
            start = perf_counter()
            beats, _ = engine(x, 22050)
            elapsed = perf_counter() - start
            end = len(x) / 22050 - 1
            score = metrics(
                [t for t in ref if 1 <= t < end],
                [float(t) for t in beats if 1 <= t < end],
            )
            writer.writerow(
                [
                    group,
                    key,
                    size,
                    split,
                    round(elapsed, 5),
                    *[score[k] for k in ("f70", "f20", "within30", "frame30")],
                ]
            )
            sys.stdout.flush()
        del engine


if __name__ == "__main__":
    main()
