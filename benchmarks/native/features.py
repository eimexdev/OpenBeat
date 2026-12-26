"""Alternative onset feature paths for benchmarks/real/fast.py."""

import ctypes as ct
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.fft import rfft


@lru_cache(maxsize=1)
def library():
    lib = ct.CDLL(str(Path(__file__).with_name("libflux.so")))
    for fn in (lib.ob_window, lib.ob_flux):
        fn.argtypes = [ct.c_void_p, ct.c_size_t] * 3
        fn.restype = ct.c_uint64
    return lib


def invoke(name, count, *arrays):
    args = []
    for a in arrays:
        if not a.flags.c_contiguous or a.dtype != np.float32:
            raise TypeError("contiguous float32 required")
        args.extend((a.ctypes.data, a.size))
    lib = library()
    if getattr(lib, name)(*args) != count or lib.blood_last_trap_code():
        raise RuntimeError(name)


@lru_cache(maxsize=2)
def plan(block):
    import pyfftw

    buf = pyfftw.empty_aligned((block, 1024), dtype="float32")
    out = pyfftw.empty_aligned((block, 513), dtype="complex64")
    return pyfftw.FFTW(buf, out, axes=(1,), threads=1, flags=("FFTW_ESTIMATE",))


def features(samples, mode="chunk", block=128):
    """Test on mono float32 at 22.05 kHz. FFTW plans are for single-threaded use."""
    x = np.ascontiguousarray(samples, dtype=np.float32)
    if x.ndim != 1 or x.size < 1280 or block < 2:
        raise ValueError("need 1280+ mono samples and block >= 2")
    frames = np.lib.stride_tricks.sliding_window_view(x, 1024)[::128]
    win = np.hanning(1024).astype(np.float32)
    if mode == "base":
        mag = np.log1p(10 * np.abs(rfft(frames * win, axis=-1)))
        delta = np.maximum(0, mag[2:] - mag[:-2])
        return delta[:, :10].mean(axis=1), delta.mean(axis=1)
    n = len(frames)
    low, full = np.empty((2, n - 2), dtype=np.float32)
    history = np.empty((block + 2, 513), dtype=np.float32)
    fftw = plan(block) if "fftw" in mode else None
    buf = fftw.input_array if fftw else np.empty((block, 1024), dtype=np.float32)
    for i in range(0, n, block):
        k = min(block, n - i)
        if "window" in mode:
            invoke("ob_window", k, x[i * 128 : (i + k - 1) * 128 + 1024], win, buf[:k])
        else:
            np.multiply(frames[i : i + k], win, out=buf[:k])
        if fftw:
            if k < block:
                buf[k:] = 0
            fftw.execute()
            spectra = fftw.output_array[:k]
        else:
            spectra = rfft(buf[:k], axis=-1)
        cur = history[2 : 2 + k]
        np.abs(spectra, out=cur)
        cur *= 10
        np.log1p(cur, out=cur)
        h = history[0 if i else 2 : 2 + k]
        out = slice(max(0, i - 2), i + k - 2)
        if "blood" in mode:
            invoke("ob_flux", len(h) - 2, h, low[out], full[out])
        else:
            delta = h[2:] - h[:-2]
            np.maximum(0, delta, out=delta)
            low[out] = delta[:, :10].mean(axis=1)
            full[out] = delta.mean(axis=1)
        history[:2] = history[k : k + 2]
    return low, full
