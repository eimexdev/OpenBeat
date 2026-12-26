# Experimental OpenBeat helper in Blood

This is a standalone CPU implementation of OpenBeat's default Pulse workflow. The executable reads media, tracks beats, fits a grid, writes analysis for the CLI or Resolve, and renders click WAVs. It can process supported WAV files on a machine without Python or FFmpeg. The experiment leaves the packaged helper and installers alone.

## Build and try it

Use the [Blood 0.0.23 release](https://github.com/anomalyco/blood/releases/tag/v0.0.23) matching your machine. Keep the extracted directory together and put it on PATH. The [experimental CI workflow](../../.github/workflows/blood.yml) pins the compiler archives for Linux x86-64 and macOS arm64. From this directory run

```sh
blood check
blood lint
blood test --release
blood build --release -o openbeat-blood
./openbeat-blood analyze --audio /path/to/song.wav
./openbeat-blood analyze --audio one.wav --also two.wav --output batch.json
./openbeat-blood analyze --audio song.wav --format lua --output beats.lua
./openbeat-blood click-track --audio song.wav --mode raw --output clicks.wav
```

The default click mode is quantized. Both commands accept `--engine pulse` and `--device auto` or `cpu`. Output files replace the destination atomically. Pick an unused name if you need to keep existing results. Pass local file paths and let your shell expand home directories. Resolve can also send a leading `--args-file` containing a UTF-8 JSON array of strings.

For a black-box test run `python3 smoke.py` from this directory. The driver uses the standard library and removes normal executables from PATH for WAV tests. With Lua installed it runs the existing Resolve module against the binary in a temporary directory. With FFmpeg installed it also converts a test file to FLAC and runs the fallback decoder.

## Try it with the Resolve scripts

On a **source** install, build the helper first. Back up the local config next to `OpenBeatCommon.lua` in `resolve/Fusion/Modules/OpenBeat`. Set the existing `python_bin` field in `OpenBeatConfig.local.lua` to the absolute executable path, keeping any other settings. For example

```lua
return {
  python_bin = "/absolute/path/to/OpenBeat/experimental/blood/openbeat-blood",
}
```

Restart Resolve and run a marker or click action. The launcher invokes a helper named `openbeat-blood` directly. The binary must remain at the configured location. Restore your config and restart to switch back. The scripts still handle Resolve APIs, marker placement, subtitles and timeline mapping. Desktop apps may inherit a different PATH from the terminal.

## What runs where

- [WAV reader](wav.blood) and [sample rate conversion](resample.blood) handle little-endian mono or stereo PCM16 and float32 at 22.05, 44.1 and 48 kHz. Downsampling uses a 64-tap Blackman-windowed sinc with SIMD dot products and 147 phases for 48 kHz. It reads whole-second blocks with additional samples on each side for filtering.
- [Streaming decoder](stream.blood) runs an external `ffmpeg` on PATH for other inputs, including video. It supplies a local filename as an argument and reads mono PCM from a pipe. The detector owns 45 seconds at a time with two seconds of context on each side. Memory for audio stays bounded. Beat lists and serialized output grow with the number of markers.
- [Spectral analysis](onset.blood) measures positive changes in log magnitude across two hops of a 512-point real FFT. [Pulse](tracker.blood) combines bass and full-range onset strength, scores periods and their harmonics by autocorrelation, then finds a smooth path through the candidate phases. Sparse regular clicks have a separate onset path. There are no trained weights.
- [Grid fitting](grid.blood) estimates a constant tempo and offset while tolerating skipped beats and outliers. [Click rendering](clicks.blood) writes stereo 48 kHz PCM16, with the classic RIFF size limit. [The CLI](main.blood) handles commands, validation and serialization.

This experiment covers the Pulse CPU helper. Use the existing Python build for CUDA, Metal, Classic, ONNX, persistent analysis caching and supported desktop installers. Unsupported options fail explicitly. This branch has no Windows runtime validation, signing or installer changes. Native and FFmpeg resampling, multichannel mixing and timestamp repair can differ from the Python decoders. Test on copies of media before relying on the markers. Loading the Lua module in tests does not verify a live Resolve session.
