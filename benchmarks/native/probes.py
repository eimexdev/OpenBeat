"""Synthetic timing cases shared by the native detector trials."""

import numpy as np

SR = 22050
TEMPOS = (60, 75, 90, 105, 120, 128, 145, 160, 180, 200)


def probes():
    for style in (
        "pulse",
        "kit",
        "offbeat",
        "swing",
        "jitter",
        "dropout",
        "intro",
        "ramp",
        "step",
        "noise_mix",
    ):
        for i, bpm in enumerate(TEMPOS):
            rng = np.random.default_rng(i)
            x = np.zeros(24 * SR)
            t = 0.14 + i * 0.013 + (4 if style == "intro" else 0)
            beats = []
            u = np.arange(int(SR * 0.16)) / SR
            kick = np.sin(2 * np.pi * (55 * u + 2 * (1 - np.exp(-50 * u)))) * np.exp(
                -28 * u
            )
            noise = rng.normal(size=len(u))
            snare = noise * np.exp(-33 * u) * 0.35
            hat = noise * np.exp(-130 * u) * 0.15

            def hit(at, wave, x=x):
                start = round(at * SR)
                if start < len(x):
                    x[start : start + len(wave)] += wave[: len(x) - start]

            while t < 24:
                n = len(beats)
                speed = 1
                if style == "ramp":
                    speed = 0.84 + 0.32 * t / 24
                if style == "step" and t >= 12:
                    speed = 1.25
                period = 60 / (bpm * speed)
                at = t + (rng.uniform(-0.035, 0.035) if style == "jitter" else 0)
                if at >= 24:
                    break
                beats.append(at)
                if style == "pulse":
                    hit(at, hat)
                elif not (style == "dropout" and 9 <= t < 14):
                    hit(at, kick if n % 2 == 0 else snare)
                    hit(
                        at + period * (2 / 3 if style == "swing" else 0.5),
                        4 * hat if style == "offbeat" else hat,
                    )
                t += period
            if style == "noise_mix":
                x += rng.normal(0, x.std(), len(x))
            yield style, bpm, x / np.max(np.abs(x)), beats
    for i in range(5):
        yield "noise", i, np.random.default_rng(i).normal(0, 0.1, 24 * SR), []
    yield "silence", 0, np.zeros(24 * SR), []
