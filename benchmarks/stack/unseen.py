"""Evaluate frozen engines on new creators with matched preprocessing."""

import csv
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scoring import metrics

from openbeat.analysis import AudioInputError, analyze_audio
from openbeat.engines import Detector


def main():
    root = Path("music/unseen")
    with (root / "loops.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 24
    with Path("benchmarks/real/loops.csv").open() as f:
        assert {r["creator"] for r in rows}.isdisjoint(
            r["creator"] for r in csv.DictReader(f)
        )
    engines = {
        "classic": analyze_audio,
        "pulse": Detector("pulse").analyze,
        "neural": Detector("neural", sys.argv[1]).analyze,
    }
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        ["kind", "id", "engine", "f70", "f20", "within30", "frame30", "detected"]
    )
    with tempfile.TemporaryDirectory() as tmp:
        for row in rows:
            duration = float(row["seconds"])
            repeats = math.ceil(12 / duration)
            x, sr = sf.read(root / (row["id"] + ".wav"), dtype="float32")
            path = Path(tmp) / (row["id"] + ".wav")
            sf.write(path, np.concatenate([x] * repeats), sr, subtype="FLOAT")
            end = duration * repeats - 1
            ref = np.arange(0, end, duration / int(row["beats"]))
            for engine, fn in engines.items():
                try:
                    times = fn(str(path)).raw_beats
                except AudioInputError as e:
                    if "No reliable" not in str(e) and "No beats" not in str(e):
                        raise
                    times = []
                score = metrics(ref[ref >= 1], [t for t in times if 1 <= t < end])
                writer.writerow(
                    [
                        row["kind"],
                        row["id"],
                        engine,
                        *[score[k] for k in ("f70", "f20", "within30", "frame30")],
                        len(times),
                    ]
                )
                sys.stdout.flush()


if __name__ == "__main__":
    main()
