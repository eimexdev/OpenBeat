"""Exercise the actual CLI and measure peak process RSS on Linux and macOS."""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import numpy as np
import soundfile as sf


def measure(command, env, folder):
    if sys.platform == "darwin":
        # BSD time reports peak RSS in bytes. Capture stderr separately from JSON.
        start = perf_counter()
        proc = subprocess.run(
            ["/usr/bin/time", "-l", *command], check=False, capture_output=True, env=env
        )
        elapsed = perf_counter() - start
        log = proc.stderr.decode(errors="replace")
        match = re.search(r"(\d+)\s+maximum resident set size", log)
        if proc.returncode or not match:
            raise RuntimeError(log)
        return proc.stdout, round(elapsed, 3), int(match[1]) // 1024

    stats = folder / "resources"
    result = subprocess.check_output(
        ["/usr/bin/time", "-f", "%e %M", "-o", str(stats), *command],
        env=env,
    )
    wall, peak = stats.read_text().split()
    return result, wall, peak


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("engine")
    parser.add_argument(
        "--binary", help="Path to an installed or packaged OpenBeat CLI"
    )
    parser.add_argument("--model")
    parser.add_argument("--lengths", type=int, nargs="+", default=[15, 180, 600])
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "engine",
            "seconds",
            "cache",
            "wall_s",
            "peak_kib",
            "bpm",
            "raw",
            "grid",
            "seam_errors",
        ]
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.wav"
        env = dict(os.environ, XDG_CACHE_HOME=tmp)
        if sys.platform == "darwin":
            env.update(HOME=tmp, LC_ALL="C")
        command = (
            [args.binary] if args.binary else [sys.executable, "-m", "openbeat.cli"]
        )
        command.extend(
            [
                "analyze",
                "--engine",
                args.engine,
                "--audio",
                str(path),
            ]
        )
        if args.model:
            command += ["--model", args.model]
        rate = 48000
        t = np.arange(rate) / rate
        pulse = np.sin(2 * np.pi * 1800 * t) * np.exp(-55 * ((t - 0.2) % 0.5))
        stereo = np.column_stack((pulse, pulse))
        for length in args.lengths:
            with sf.SoundFile(path, "w", rate, channels=2) as f:
                for _ in range(length):
                    f.write(stereo)
            for state in ("miss", "hit"):
                result, wall, peak = measure(command, env, Path(tmp))
                if state == "miss":
                    previous = result
                else:
                    assert previous == result
                record = json.loads(result)
                raw = np.asarray(record["raw_beats"])
                assert (
                    np.all(np.diff(raw) > 0) and raw.min() >= 0 and raw.max() <= length
                )
                seams = sum(
                    np.sum(abs(raw - s) < 1) != 4 for s in range(45, length, 45)
                )
                writer.writerow(
                    [
                        args.engine,
                        length,
                        state,
                        wall,
                        peak,
                        round(record["tempo_bpm"], 3),
                        len(raw),
                        len(record["quantized_beats"]),
                        seams,
                    ]
                )
                sys.stdout.flush()


if __name__ == "__main__":
    main()
