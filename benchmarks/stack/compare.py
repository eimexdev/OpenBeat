"""Measure raw event placement including stream boundaries and activity checks."""

import csv
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import soundfile as sf
from scoring import metrics
from sweep import corpus

from openbeat.analysis import AudioInputError, analyze_audio
from openbeat.engines import Detector


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        ["set", "id", "engine", "wall", "f70", "f20", "within30", "frame30"]
    )
    with tempfile.TemporaryDirectory() as tmp:
        for mode in sys.argv[1:]:
            if mode == "classic":
                label, analyze = mode, analyze_audio
            elif mode == "pulse":
                label, analyze = mode, Detector("pulse").analyze
            else:
                label, analyze = (
                    "neural",
                    Detector("neural", mode, device="cpu").analyze,
                )
            for group, key, _, x, ref in corpus():
                path = Path(tmp) / f"{key}-{label}.wav"
                sf.write(path, x, 22050, subtype="FLOAT")
                start = perf_counter()
                try:
                    beats = analyze(str(path)).raw_beats
                except AudioInputError as e:
                    if "No reliable" not in str(e) and "No beats" not in str(e):
                        raise
                    beats = []
                wall = perf_counter() - start
                end = len(x) / 22050 - 1
                score = metrics(
                    [t for t in ref if 1 <= t < end],
                    [float(t) for t in beats if 1 <= t < end],
                )
                writer.writerow(
                    [
                        group,
                        key,
                        label,
                        round(wall, 5),
                        *[score[k] for k in ("f70", "f20", "within30", "frame30")],
                    ]
                )
                sys.stdout.flush()


if __name__ == "__main__":
    main()
