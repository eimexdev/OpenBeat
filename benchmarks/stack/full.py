"""Check long performances and the four seconds surrounding each block transition."""

import csv
import sys
from pathlib import Path

import soundfile as sf
from scoring import metrics, piano

from openbeat.analysis import AudioInputError, analyze_audio
from openbeat.engines import BLOCK_SECONDS, Detector


def around_boundaries(events, end):
    nearby = []
    for t in events:
        seam = round(t / BLOCK_SECONDS) * BLOCK_SECONDS
        if 0 < seam <= end - 2 and abs(t - seam) < 2:
            nearby.append(t)
    return nearby


def main(model):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "engine",
            "seconds",
            "references",
            "within30",
            "frame30",
            "seam_references",
            "seam_within30",
        ]
    )
    engines = {
        "classic": analyze_audio,
        "pulse": Detector("pulse").analyze,
        "neural": Detector("neural", model, device="cpu").analyze,
    }
    with Path("benchmarks/real/manifest.csv").open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        path = Path("music/ishizaka") / (row["id"] + ".wav")
        duration = sf.info(path).duration
        reference = piano(path.with_suffix(".csv"), limit=duration)[0][0]
        end = min(duration, reference[-1]) - 1
        ref = [t for t in reference if 1 <= t < end]

        seam = around_boundaries(ref, end)
        for label, analyze in engines.items():
            try:
                events = analyze(str(path)).raw_beats
            except AudioInputError as exc:
                if "No reliable" not in str(exc) and "No beats" not in str(exc):
                    raise
                events = []
            events = [t for t in events if 1 <= t < end]
            score = metrics(ref, events)
            near = metrics(seam, around_boundaries(events, end))
            writer.writerow(
                [
                    row["id"],
                    label,
                    round(duration, 3),
                    len(ref),
                    score["within30"],
                    score["frame30"],
                    len(seam),
                    near.get("within30", ""),
                ]
            )
            sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1])
