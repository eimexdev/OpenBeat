"""Time three fresh, uncached CLI runs per engine on a real performance (Linux)."""

import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr


def main(model):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["engine", "trial", "wall_s", "peak_kib", "raw", "bpm"])
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        path = root / "piano.wav"
        samples, rate = sf.read(
            "music/ishizaka/2198.wav", frames=180 * 44100, dtype="float32"
        )
        mono = soxr.resample(samples, rate, 48000)
        assert len(mono) == 180 * 48000
        sf.write(path, np.column_stack((mono, mono)), 48000, subtype="PCM_16")
        stats = root / "stats"
        engines = ["classic", "pulse", "neural"]
        previous = {}
        for trial in range(3):
            for engine in engines[trial:] + engines[:trial]:
                env = dict(os.environ, XDG_CACHE_HOME=str(root / f"{trial}-{engine}"))
                command = [
                    "/usr/bin/time",
                    "-f",
                    "%e %M",
                    "-o",
                    str(stats),
                    sys.executable,
                    "-m",
                    "openbeat.cli",
                    "analyze",
                    "--audio",
                    str(path),
                    "--engine",
                    engine,
                ]
                if engine == "neural":
                    command.extend(["--model", model, "--device", "cpu"])
                data = json.loads(subprocess.check_output(command, env=env))
                assert data == previous.setdefault(engine, data)
                writer.writerow(
                    [
                        engine,
                        trial + 1,
                        *stats.read_text().split(),
                        len(data["raw_beats"]),
                        round(data["tempo_bpm"], 3),
                    ]
                )
                sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1])
