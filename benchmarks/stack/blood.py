"""Compare the native helper with fresh Pulse CPU processes on Linux."""

import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr
from scoring import metrics, piano

ROOT = Path("experimental/blood")


def recordings(tmp):
    with Path("benchmarks/real/manifest.csv").open() as f:
        for row in csv.DictReader(f):
            path = Path("music/ishizaka") / (row["id"] + ".wav")
            duration = sf.info(path).duration
            ref = piano(path.with_suffix(".csv"), duration)[0][0]
            yield "piano", path, ref, min(duration, ref[-1]) - 1

    folder = Path("music/unseen")
    with (folder / "loops.csv").open() as f:
        rows = list(csv.DictReader(f))
    with Path("benchmarks/stack/creators.csv").open() as f:
        assert rows == list(csv.DictReader(f))
    for row in rows:
        seconds = float(row["seconds"])
        copies = math.ceil(12 / seconds)
        path = tmp / (row["id"] + ".wav")
        samples, sr = sf.read(folder / path.name, dtype="float32")
        sf.write(path, np.concatenate([samples] * copies), sr, subtype="FLOAT")
        end = seconds * copies - 1
        yield row["kind"], path, np.arange(0, end, seconds / int(row["beats"])), end


def measure(command, path, tmp):
    stats = tmp / "rss"
    with tempfile.TemporaryDirectory(dir=tmp) as cache:
        env = dict(
            os.environ,
            XDG_CACHE_HOME=cache,
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
        )
        if command[0] == ROOT / "openbeat-blood":
            env["PATH"] = "/nonexistent"
        start = time.perf_counter()
        result = subprocess.run(
            [
                "/usr/bin/time",
                "-f",
                "%M",
                "-o",
                stats,
                *command,
                "analyze",
                "--device",
                "cpu",
                "--audio",
                path,
            ],
            check=False,
            env=env,
            capture_output=True,
            text=True,
        )
        seconds = round(time.perf_counter() - start, 5)
    if result.returncode:
        if result.returncode != 1 or "No reliable pulse" not in result.stderr:
            raise RuntimeError(result.stderr)
        beats = []
    else:
        beats = json.loads(result.stdout)["raw_beats"]
    return beats, [seconds, int(stats.read_text().splitlines()[-1])]


def compare(tmp, commands):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "set",
            "id",
            "engine",
            "seconds",
            "peak_kib",
            "beats",
            "within30",
            "frame30",
            "same_raw",
            "shared_events",
        ]
    )
    for i, (group, path, ref, end) in enumerate(recordings(tmp)):
        results = {}
        for label in (commands if i % 2 else reversed(commands)):
            results[label] = measure(commands[label], path, tmp)
        for label in commands:
            times, stats = results[label]
            score = metrics(
                ref[(ref >= 1) & (ref < end)], [t for t in times if 1 <= t < end]
            )
            writer.writerow(
                [
                    group,
                    path.stem,
                    label,
                    *stats,
                    len(times),
                    score["within30"],
                    score["frame30"],
                    int(times == results["python"][0]),
                    len(set(times).intersection(results["python"][0])),
                ]
            )
        sys.stdout.flush()

    samples, sr = sf.read(
        "music/ishizaka/2198.wav", frames=180 * 44100, dtype="float32"
    )
    mono = soxr.resample(samples, sr, 48000)
    for seconds in (15, 180, 900):
        path = tmp / "stereo.wav"
        with sf.SoundFile(path, "w", 48000, 2, subtype="PCM_16") as audio:
            for _ in range(math.ceil(seconds / 180)):
                audio.write(np.repeat(mono[: seconds * 48000, None], 2, axis=1))
        for trial in range(12):
            for label in (commands if trial % 2 else reversed(commands)):
                times, stats = measure(commands[label], path, tmp)
                writer.writerow(
                    [
                        f"{seconds}s",
                        trial + 1,
                        label,
                        *stats,
                        len(times),
                        "",
                        "",
                        "",
                        "",
                    ]
                )
            sys.stdout.flush()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        compare(
            Path(folder),
            {
                "python": [sys.executable, "-m", "openbeat.cli"],
                "blood": [ROOT / "openbeat-blood"],
            },
        )
