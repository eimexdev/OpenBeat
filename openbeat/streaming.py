"""Bounded-memory mono decoding for engines that consume consecutive windows."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import soundfile as sf

from openbeat.analysis import (
    ANALYSIS_TARGET_SR,
    SNDFILE_EXTENSIONS,
    AudioInputError,
    _cannot_read,
    _iter_ffmpeg,
    _TimelineWriter,
    check_audio_source,
)


def _decode(path: str) -> Iterator[np.ndarray]:
    # libsndfile's MPEG decoder can lose the bit reservoir on successive
    # partial reads. Keep the same decoder state throughout an MP3 in PyAV.
    suffix = Path(path).suffix.lower()
    if suffix in SNDFILE_EXTENSIONS and suffix != ".mp3":
        emitted = False
        try:
            with sf.SoundFile(path) as source:
                writer = _TimelineWriter(source.samplerate, ANALYSIS_TARGET_SR)
                frames = 0
                for chunk in source.blocks(
                    blocksize=32768, dtype="float32", always_2d=True
                ):
                    frames += len(chunk)
                    for samples in writer.write(chunk.mean(axis=1)):
                        emitted = True
                        yield samples
                if not frames:
                    raise AudioInputError(f"No audio samples found in {path}")
                emitted = True
                yield from writer.flush()
                # librosa.resample pads to ceil(length * ratio). Soxr rounds.
                expected = (
                    frames * ANALYSIS_TARGET_SR + source.samplerate - 1
                ) // source.samplerate
                if expected > writer.written:
                    yield np.zeros(expected - writer.written, dtype=np.float32)
                return
        except sf.SoundFileError as exc:
            # Never restart decoding from zero once downstream has consumed data.
            if emitted:
                raise _cannot_read(path, "the audio track is damaged.") from exc
    yield from _iter_ffmpeg(path, ANALYSIS_TARGET_SR)


def iter_audio(path: str | Path, block_seconds: float = 30) -> Iterator[np.ndarray]:
    """Yield contiguous independent mono float32 blocks, with a short unpadded tail."""
    size = round(block_seconds * ANALYSIS_TARGET_SR)
    if size <= 0:
        raise ValueError("block_seconds must span at least one sample")
    path = str(Path(path).expanduser().resolve())
    check_audio_source(path)
    block = np.empty(size, dtype=np.float32)
    used = 0
    for samples in _decode(path):
        while samples.size:
            count = min(size - used, len(samples))
            block[used : used + count] = samples[:count]
            samples = samples[count:]
            used += count
            if used == size:
                yield block
                block = np.empty(size, dtype=np.float32)
                used = 0
    if used:
        yield block[:used].copy()
