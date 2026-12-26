"""Optional CPU and CUDA runtime for the OpenBeat export of Beat This! small0."""

import base64
import math
import sys
from contextlib import redirect_stdout

import numpy as np

CUDA = "CUDAExecutionProvider"
CPU = "CPUExecutionProvider"


def _open_session(ort, path, options, device):
    """Use native ORT providers. Only auto may silently use a CPU session."""
    if device not in ("cpu", "cuda", "auto"):
        raise ValueError(f"Unknown inference device: {device}")
    use_cuda = device != "cpu" and CUDA in ort.get_available_providers()
    if use_cuda:
        try:
            # ORT can print provider diagnostics to stdout, which would corrupt CLI JSON.
            with redirect_stdout(sys.stderr):
                ort.preload_dlls(directory="")
                # TF32 flipped a borderline downbeat on Ampere. Keep FP32 parity.
                providers = [(CUDA, {"use_tf32": "0"}), CPU]
                session = ort.InferenceSession(path, options, providers=providers)
        except Exception:
            if device == "cuda":
                raise
        else:
            if CUDA in session.get_providers():
                if device == "cuda":
                    session.disable_fallback()
                return session
    if device == "cuda":
        raise RuntimeError(
            "CUDA is unavailable. Install onnxruntime-gpu with compatible NVIDIA "
            "drivers, CUDA and cuDNN, or use --device cpu."
        )
    return ort.InferenceSession(path, options, providers=[CPU])


def _peaks(logits):
    padded = np.pad(logits, 3, constant_values=-np.inf)
    maxima = np.lib.stride_tricks.sliding_window_view(padded, 7).max(axis=1)
    indices = np.flatnonzero((logits > 0) & (maxima == logits))
    peaks = []
    count = 0
    for index in indices:
        if peaks and index - peaks[-1] <= 1:
            count += 1
            peaks[-1] += (index - peaks[-1]) / count
        else:
            count = 1
            peaks.append(float(index))
    return np.asarray(peaks) / 50


class OrtBeats:
    """One inference session reusable across mono clips, with bounded FFT and attention windows."""

    def __init__(self, model_path, threads=2, chunk_size=800, *, device="cpu"):
        if not 1 <= threads <= 256 or not 1 <= chunk_size <= 1488:
            raise ValueError("Expected 1–256 threads and 1–1488 usable frames")
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = _open_session(ort, str(model_path), options, device)
        self.device = "cuda" if CUDA in self.session.get_providers() else "cpu"
        self.chunk_size = chunk_size
        encoded = self.session.get_modelmeta().custom_metadata_map.get("openbeat_mel")
        if not encoded:
            raise ValueError(
                "Missing OpenBeat filter bank. Use benchmarks/onnx/export_model.py"
            )
        self.mel = np.frombuffer(base64.b64decode(encoded), dtype="<f4").reshape(
            513, 128
        )
        self.window = np.hanning(1025)[:-1].astype(np.float32)

    def _spectrogram(self, samples):
        from numpy.fft import rfft

        frames = np.lib.stride_tricks.sliding_window_view(
            np.pad(samples, 512, mode="reflect"), 1024
        )[::441]
        mel = np.empty((len(frames), 128), dtype=np.float32)
        for i in range(0, len(frames), 800):
            spectrum = np.abs(rfft(frames[i : i + 800] * self.window, axis=-1)) / 32
            mel[i : i + 800] = spectrum @ self.mel
        mel *= 1000
        return np.log1p(mel, out=mel)

    def logits(self, signal, sr=22050):
        """Return beat and downbeat logits at 50 Hz."""
        signal = np.asarray(signal, dtype=np.float32)
        if signal.ndim != 1 or not signal.size or sr <= 0:
            raise ValueError(
                "Expected nonempty mono samples with a positive sample rate"
            )
        if sr != 22050:
            import soxr

            signal = soxr.resample(signal, sr, 22050)
        spect = self._spectrogram(signal)
        total = len(spect)
        parts = math.ceil(total / self.chunk_size)
        width = math.ceil(total / parts)
        padded = np.pad(spect, ((6, 6), (0, 0)))
        beats = np.empty(total, dtype=np.float32)
        downs = np.empty_like(beats)
        for i in range(parts):
            start = min(i * width, total - width)
            data = padded[None, start : start + width + 12]
            b, d = self.session.run(["beat", "downbeat"], {"mel": data})
            # Keep the earlier chunk in any overlap, as in upstream inference.
            offset = i * width - start
            beats[i * width : start + width] = b[0, 6 + offset : -6]
            downs[i * width : start + width] = d[0, 6 + offset : -6]
        return beats, downs

    def __call__(self, signal, sr=22050):
        beat, down = map(_peaks, self.logits(signal, sr))
        if beat.size and down.size:
            right = np.searchsorted(beat, down).clip(0, len(beat) - 1)
            left = (right - 1).clip(0)
            down = np.where(
                abs(beat[right] - down) < abs(beat[left] - down),
                beat[right],
                beat[left],
            )
        return beat, np.unique(down)
