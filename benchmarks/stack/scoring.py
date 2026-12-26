"""Event matching, frame metrics and score-derived piano references."""

import csv
import math

import numpy as np


def match(ref, pred, tolerance):
    """Maximum cardinality one-to-one matching of sorted events."""
    j = 0
    errors = []
    for t in ref:
        while j < len(pred) and pred[j] < t - tolerance:
            j += 1
        if j < len(pred) and pred[j] <= t + tolerance:
            errors.append(pred[j] - t)
            j += 1
    return errors


def metrics(ref, pred):
    if not len(ref):
        return {}

    def f(n):
        return round(2 * n / (len(ref) + len(pred)), 5)

    errors = match(ref, pred, 0.07)
    out = {"f70": f(len(errors)), "f20": f(len(match(ref, pred, 0.020)))}
    if len(errors):
        out.update(
            bias_ms=round(np.median(errors) * 1000, 2),
            abs_ms=round(np.median(np.abs(errors)) * 1000, 2),
        )
    for fps in (24, 30, 60):
        a, b = ([math.floor(t * fps + 0.5) for t in times] for times in (ref, pred))
        out[f"frame{fps}"] = f(len(match(a, b, 0)))
        out[f"within{fps}"] = f(len(match(a, b, 1)))
    return out


def piano(path, limit=45):
    with path.open() as f:
        pairs = [
            (float(r["start_beat"]), int(r["start_time"]) / 44100)
            for r in csv.DictReader(f)
        ]
    b, t = np.array(sorted((b, t) for b, t in pairs if t < limit)).T
    b, idx = np.unique(b, return_index=True)
    t = t[idx]
    assert (np.diff(t) >= 0).all()
    pace = 60 * (b[-1] - b[0]) / (t[-1] - t[0])
    step = 2.0 ** round(math.log2(pace / 110))

    def times(scale):
        points = np.arange(math.ceil(b[0] / scale) * scale, b[-1] + 1e-7, scale)
        return np.interp(points, b, t)

    return [times(step * k) for k in (1, 0.5, 2)], step
