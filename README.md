# OpenBeat

OpenBeat is a free, open-source beat editing toolkit for DaVinci Resolve. It is built to work in the non-Studio version of DaVinci Resolve by avoiding the custom `UIManager` windows that no longer run there.

OpenBeat is an independent community project. It is not an official Resolve component and is not distributed or endorsed as part of any commercial third-party tool.

## What It Does

- Creates timeline markers at detected beat positions
- Creates clip markers on matching source clips and timeline instances
- Renders beat-click WAV files for manual timeline placement
- Exports beat-based subtitle files
- Supports both `Quantized` and `Raw Beats` analysis modes

## Get OpenBeat

Free beat editing tools for DaVinci Resolve.

Download the macOS or Windows installer from the [latest GitHub Release](https://github.com/eimexdev/OpenBeat/releases/latest), or run OpenBeat from source. For step-by-step setup, update, and uninstall instructions, use [docs/install.md](docs/install.md). If you want source setup notes, use [docs/development.md](docs/development.md).

## Use It

1. Place the playhead over the target timeline audio clip.
2. Run an OpenBeat action from `Workspace > Scripts > OpenBeat`.
3. If audio clips overlap, OpenBeat uses the usable source on the lowest-numbered audio track.

Available actions:

- `Create Timeline Markers`
- `Create Clip Markers`
- `Create Beat Click Audio`
- `Export Subtitles`

Each action is available in both `Quantized` and `Raw Beats` variants.

For a first edit, try **Create Timeline Markers (Raw Beats)**. Pulse follows changes in the performance. Quantized actions fit a single tempo and extend it across the source, including rests.

## Command line

The installer includes the command line tool with the Resolve scripts. See [installed paths](docs/install.md#command-line). To use it independently with Python 3.11 or later, run `python -m pip install .` from the repository root in a virtual environment.

```sh
openbeat analyze --audio song.wav
openbeat analyze --audio song.wav --also second.mp4 --output beats.json
openbeat click-track --audio song.wav --mode raw --output clicks.wav
```

Analysis prints JSON. A single file returns an object with `raw_beats` and `quantized_beats` in seconds. Adding `--also` returns an array in input order and reuses the detector. See [CLI options and optional Metal and CUDA acceleration](docs/development.md#beat-detection).

## Current Status

- OpenBeat runs as menu scripts under `Workspace > Scripts > OpenBeat`
- Timeline markers and clip markers are the most reliable actions today
- Click tracks and subtitles are reliable as generated files, but automatic placement in the timeline is still best-effort
- Generated files are written next to the source audio file
- Reads WAV, AIFF, FLAC, MP3, M4A, and AAC files, and the audio of video files such as MOV and MP4 (see the [user guide](docs/guide.md#supported-audio-formats))

## Docs

- [Beat detection benchmarks and methodology](benchmarks/stack/README.md)
- [Install guide](docs/install.md)
- [User guide](docs/guide.md)
- [Development notes](docs/development.md)
- [Release checklist](docs/release-checklist.md)
- [Docs index](docs/README.md)

## License

OpenBeat is released under the [MIT License](LICENSE). The installers also bundle third-party libraries, including FFmpeg under the LGPL; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
