# OpenBeat engine comparison

**Pulse is the default.** See the separate [Pulse Metal and CUDA measurements](gpu.md) for GPU throughput and startup costs. It gave the best combination of CPU time, peak memory and marker accuracy on the material we tested. Neural scored highest on short loops and supports optional [NVIDIA acceleration](../onnx/README.md#nvidia-verification). Classic retains the previous Librosa algorithm. See [CLI usage](../../docs/development.md#beat-detection) and [interactive results](results.html).

## Real recordings

Each entry is the mean raw beat F1 score on a 0–100 scale. We round event times to the nearest frame at 30 fps and count one-to-one matches within one frame. Missing beats and extra markers both lower F1. Every recording has equal weight. We include abstentions as zero. The [scoring code](scoring.py) also measures exact frames and 20 and 70 ms tolerances.

| Material | Classic | Pulse | Neural |
|---|---:|---:|---:|
| 24 loops from additional creators | 52.7 | 66.6 | 72.2 |
| 12 mixed loops from that group | 43.8 | 69.1 | 74.7 |
| 12 percussion loops from that group | 61.6 | 64.1 | 69.8 |
| 32 earlier drum loops | 40.4 | 67.4 | 67.7 |
| First 45 seconds of 39 piano pieces | 41.6 | 73.8 | 64.3 |
| Same 39 pieces in full | 36.9 | 67.2 | 59.6 |
| Four seconds around internal block boundaries in those pieces | 35.1 | 62.7 | 55.6 |

[Full performances](full.csv) cover 81.5 minutes, with 8,390 reference events, 627 near boundaries. The drop near boundaries deserves more work. This subset also differs musically from the rest. The three algorithms can follow different pulse levels. For example, on the [three-minute piano test](recording.csv), Neural estimated 49 BPM and the others estimated 98 BPM.

- [Freesound Loop Dataset](https://zenodo.org/records/3967852). The fetcher requests only CC0 audio. We selected well-cut 4/4 loops with defined tempo, consistent eligible BPM labels and durations within 45 ms of a whole number of bars. The [development set](../real/loops.csv) uses seed 28. The [additional set](creators.csv) uses seed 813, one loop per creator and excludes all development creators. We chose the latter after detector tuning, then reran it during integration. We repeated complete loops to reach at least 12 seconds. The reference starts at zero and divides loop duration by the annotated beat count. These are grid targets. Swing and leading silence can move the perceived beat. Both new detectors abstained on mixed loop 350814. [All 24 results](unseen.csv).
- [MusicNet](https://zenodo.org/records/5120004) via [this mirror](https://huggingface.co/datasets/DreamyWanderer/MusicNet). The [manifest](../real/manifest.csv) selects 39 [public-domain performances by Kimiko Ishizaka](https://kimikoishizaka.bandcamp.com/album/bach-well-tempered-clavier-book-1). We interpolate aligned note starts at regular score positions. For each excerpt or full piece, we scale the score step by powers of two to put the reference tempo closest to 110 BPM on a log scale. This choice is independent of detector output. The original excerpts and drum loops were used during development. See [Classic](classic.csv), [Pulse](pulse.csv) and [Neural](neural.csv).
- We exclude the first and last second. The full-piece check stops one second before the last reference event or file end, whichever comes first. Only complete ±2 s windows around internal 45 s boundaries contribute to the boundary check.

These references are proxies for editing decisions. They lack listener taps and broad coverage of full modern mixes, dialogue and live tempo changes. We have no assurance of disjointness from upstream training data. The 95 recordings are too few to train and validate a new model. Scores describe this sample.

## CPU performance

Linux x86-64, one 4-vCPU worker, 48 kHz stereo PCM, Python 3.11.15. Times include a fresh source CLI process, decoding and JSON generation. The OS file cache and Classic's compiled functions were warm. Analysis caches were empty. Peak memory is process RSS. The three-minute input is MusicNet 2198, converted to stereo. Each engine ran three times in rotating order. All repeats returned identical results for a given engine.

| [Median of three runs](recording.csv) | Wall time | Peak RSS |
|---|---:|---:|
| Classic | 3.48 s | 439 MiB |
| Pulse | 0.43 s | 82 MiB |
| Neural on CPU | 3.37 s | 255 MiB |

A separate generated 120 BPM decay test measured longer inputs. Each row uses one fresh process per engine. Cached reruns returned byte-identical JSON.

| Duration | [Classic](classic-time.csv) | [Pulse](pulse-time.csv) | [Neural](nn-time.csv) |
|---|---:|---:|---:|
| 180 s | 3.57 s / 439 MiB | 0.53 s / 82 MiB | 3.35 s / 257 MiB |
| 600 s | 4.54 s / 808 MiB | 1.09 s / 83 MiB | 10.56 s / 260 MiB |
| 1,800 s | untested | 3.53 s / 83 MiB | untested |

Pulse found 3,600 events on the 30-minute test with the expected four beats in every two-second boundary check. The delivered app also incurs packaging and Resolve overhead. A separate Linux PyInstaller directory build used 89 MiB and 0.41 s on the full 197.93 s of 2198. Its cache hit took 0.30 s.

## Mac startup and packaging

An 11-core M3 Pro with 18 GiB RAM, macOS 27.2 and native Python 3.11.15 ran the same generated stereo fixture with the pinned build requirements. Processes ran sequentially at nice +10 with single-thread limits while the Mac had other work running. One-minute load averages were 3.16 at the beginning and 3.38 at the end. Memory pressure stayed normal. Treat first-launch and single-run times as observations on that machine.

| Mac runtime | First help | Repeat help | 180 s miss | Cache hit |
|---|---:|---:|---:|---:|
| Self-extracting executable | 12.28 s | 3.39 s | 5.54 s | 4.82 s |
| Directory build | 4.13 s | 0.21 s | 0.40 s | 0.19 s |
| Staged directory build | 2.45 s | 0.19 s | 0.40 s | 0.19 s |

The staged 180 s analysis peaked at 84.6 MiB. The source Pulse CLI took 0.30, 0.28 and 0.28 s for three misses. At 600 s it took 0.66 s, peaked at 73.6 MiB and found all 1,200 events. Classic took 18.89 s for the first 180 s run with cold JIT compilation, then 1.86 s with compiled code cached. All Pulse builds produced identical JSON. [Individual observations](macos.csv).

The directory runtime keeps dependencies unpacked between actions. Archive transfer preserved 21 internal links. Packaging materialized regular files and verified 600 manifest entries. The unsigned arm64 package expanded to 602 verified files including both manifests. These tests ran the staged executable outside Resolve. CI also runs a staged smoke test on both architectures and installs the combined package on Apple silicon.

To time a Mac build from a virtual environment with OpenBeat installed, run `python benchmarks/stack/verify.py pulse --binary dist/openbeat/openbeat`. Omit `--binary` to measure the Python CLI. Time first launch separately with `/usr/bin/time -l dist/openbeat/openbeat --help`.

## Implementation choices

- Pulse and Neural stream mono float32 at 22,050 Hz. SoundFile handles uncompressed audio and several other formats. PyAV preserves decoder state for MP3 and places video audio on the media timeline. The engines own 45-second blocks with two seconds of neighboring audio on each side. A tail under two seconds joins its predecessor. We suppress duplicates within 120 ms and predictions surrounded by digital silence. Signal memory stays bounded. Marker lists and JSON grow with duration.
- Pulse measures positive changes in log spectra with a separate bass contribution, using 512-sample windows and 256-sample hops. Harmonic autocorrelation suggests a period. Dynamic programming follows the strongest path through nearby beat phases. A separate path handles isolated, regularly spaced clicks through rests and tempo changes. A NumPy FFT and short convolution reduced peak RSS by about 21 MiB relative to the SciPy implementation with unchanged scores across these 95 recordings.
- [Blood](../native/README.md) shortened a predecessor's 24-second detector time from 10.64 to 8.08 ms on predecoded samples. It used different spectra. Portability and cold CLI time favored the NumPy implementation here.
- Neural uses a local Beat This! small0 ONNX export, two CPU threads, balanced windows of up to 1,100 usable frames and local attack correction. We tried 400, 800, 1,100 and 1,488 frames on [47 development clips](tune.csv) before the final attention fusion. We chose 1,100 for comparable loop accuracy to 1,488 and shorter attention windows. The integrated measurements use the final export.
- Both new engines reject low-variation blocks and require at least three detected beats. They can miss sustained or heavily compressed material and can still mistake speech or fluctuating noise for music. Quantized markers use the legacy whole-file grid fit and can extend through rests.

## Reproduce

Use a Linux worker with GNU time, curl and Python 3.11. Run from the repository root. Follow the [export instructions](../onnx/README.md) in an isolated environment first. The model used here has SHA-256 `c1479b35557fc74f440d0495f4aa2757a3f34cb3e50cf8490a78868e359bef3f`. Audio and model weights stay out of Git.

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e '.[neural]' remotezip av==18.1.1 numpy==2.4.6 soundfile==0.14.0 librosa==0.11.0 soxr==1.2.0 onnxruntime==1.32.0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
model=/path/to/small0.onnx
python benchmarks/real/fetch.py
python benchmarks/real/loops.py
python benchmarks/real/loops.py --unseen
diff music/loops/loops.csv benchmarks/real/loops.csv
diff music/unseen/loops.csv benchmarks/stack/creators.csv
b=benchmarks/stack
python -m unittest discover -s "$b"
python "$b/sweep.py" "$model" 400 800 1100 1488 --split tune > "$b/tune.csv"
python "$b/compare.py" classic > "$b/classic.csv"
python "$b/compare.py" pulse > "$b/pulse.csv"
python "$b/compare.py" "$model" > "$b/neural.csv"
python "$b/unseen.py" "$model" > "$b/unseen.csv"
python "$b/full.py" "$model" > "$b/full.csv"
python "$b/verify.py" classic > "$b/classic-time.csv"
python "$b/verify.py" pulse --lengths 15 180 600 1800 > "$b/pulse-time.csv"
python "$b/verify.py" neural --model "$model" > "$b/nn-time.csv"
python "$b/recording.py" "$model" > "$b/recording.csv"
python "$b/report.py" > "$b/summary.txt"
```
