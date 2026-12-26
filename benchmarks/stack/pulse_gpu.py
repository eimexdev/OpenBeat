"""Measure fresh CLI processes and warmed, synchronized Pulse calls on the same input."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
import soundfile as sf

from openbeat import pulse
from openbeat.engines import SR, Detector
from openbeat.pulse_gpu import get_backend
from openbeat.streaming import iter_audio


def fixture(path, seconds):
    rate = 48000
    t = np.arange(rate) / rate
    cycle = np.sin(2 * np.pi * 1800 * t) * np.exp(-55 * ((t - 0.2) % 0.5))
    stereo = np.column_stack((cycle, cycle))
    with sf.SoundFile(path, "w", rate, channels=2, subtype="PCM_16") as f:
        for _ in range(seconds):
            f.write(stereo)


def compare(cpu, gpu):
    if len(cpu) != len(gpu):
        raise AssertionError(f"Different marker counts: {len(cpu)} vs {len(gpu)}")
    delta = np.max(np.abs(np.asarray(cpu) - gpu), initial=0.0)
    print(f"{len(cpu)} events, max difference {1000 * delta:.4f} ms")
    np.testing.assert_allclose(cpu, gpu, rtol=0, atol=1 / SR)


def fresh(path, gpu, repeat, others=()):
    devices = ["cpu", gpu]
    results = {}
    times = {key: [] for key in devices}
    for i in range(repeat):
        for device in devices if i % 2 == 0 else reversed(devices):
            with tempfile.TemporaryDirectory() as tmp:
                env = dict(os.environ, HOME=tmp, LOCALAPPDATA=tmp, XDG_CACHE_HOME=tmp)
                cmd = [
                    sys.executable,
                    "-m",
                    "openbeat.cli",
                    "analyze",
                    "--audio",
                    str(path),
                    "--device",
                    device,
                ]
                for extra in others:
                    cmd.extend(["--also", str(extra)])
                start = perf_counter()
                output = subprocess.check_output(cmd, env=env)
                times[device].append(perf_counter() - start)
                result = json.loads(output)
                batch = result if others else [result]
                assert len({r["audio_path"] for r in batch}) == 1 + len(others)
                assert results.setdefault(device, batch) == batch
    print(
        f"{1 + len(others)} x {path.name}",
        "fresh CLI (s)",
        {d: [round(v, 4) for v in vs] for d, vs in times.items()},
    )
    for key in ("raw_beats", "quantized_beats"):
        cpu = [v for rec in results["cpu"] for v in rec[key]]
        accelerated = [v for rec in results[gpu] for v in rec[key]]
        assert [len(rec[key]) for rec in results["cpu"]] == [
            len(rec[key]) for rec in results[gpu]
        ]
        compare(cpu, accelerated)


def warm(x, gpu):
    backend = get_backend(gpu)
    cpu = Detector("pulse", device="cpu")
    accelerated = Detector("pulse", device=gpu)
    # NumPy conversion in the backend synchronizes every call, including transfers.
    for name, calls in [
        (
            "onset",
            [
                lambda: pulse.onset(x, SR, 512, 256),
                lambda: pulse.onset(x, SR, 512, 256, backend=backend),
            ],
        ),
        ("detector", [lambda: cpu.detect(x), lambda: accelerated.detect(x)]),
    ]:
        a, b = [fn() for fn in calls]
        if name == "onset":
            print("max normalized flux error", float(np.max(np.abs(a - b))))
        else:
            compare(a, b)
        elapsed = [[], []]
        for i in range(11):
            for j in (i % 2, 1 - i % 2):
                start = perf_counter()
                calls[j]()
                elapsed[j].append(perf_counter() - start)
        print(name, "warm ms (CPU, GPU)", [round(1000 * median(v), 3) for v in elapsed])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("device", choices=("metal", "cuda"))
    p.add_argument("--audio", type=Path)
    p.add_argument("--lengths", nargs="+", type=int, default=[180, 600])
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument(
        "--batch",
        type=int,
        default=1,
        help="Also analyze this many distinct paths to the --audio file",
    )
    args = p.parse_args()
    if args.batch < 1 or args.repeat < 1 or min(args.lengths) < 3:
        p.error(
            "Use positive repeat and batch counts and lengths of at least three seconds"
        )
    if args.batch > 1 and not args.audio:
        p.error("--batch requires --audio")
    with tempfile.TemporaryDirectory() as tmp:
        # Preserve compiled CUDA kernels between fresh CLI processes.
        os.environ.setdefault("CUPY_CACHE_DIR", str(Path(tmp) / "cupy"))
        for seconds in args.lengths:
            path = Path(tmp) / f"{seconds}.wav"
            fixture(path, seconds)
            fresh(path, args.device, args.repeat)
        if args.audio:
            fresh(args.audio, args.device, args.repeat)
            if args.batch > 1:
                others = []
                for i in range(1, args.batch):
                    target = Path(tmp) / f"copy-{i}{args.audio.suffix}"
                    try:
                        target.hardlink_to(args.audio.resolve())
                    except OSError:
                        shutil.copyfile(args.audio, target)
                    others.append(target)
                fresh(args.audio, args.device, args.repeat, others)
        paths = [path, args.audio] if args.audio else [path]
        for path in paths:
            print(path.name, "first 45 seconds")
            warm(next(iter_audio(path, 45)), args.device)


if __name__ == "__main__":
    main()
