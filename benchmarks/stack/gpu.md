# Pulse on Apple Metal and NVIDIA CUDA

Use the [optional GPU extras](../../docs/development.md#pulse-on-metal-or-cuda) when processing enough audio in one process to amortize initialization. Pulse defaults to CPU for interactive work. No neural model is involved.

## Elapsed time

Median seconds for three new CLI processes per device, including imports, decoding, analysis, cache writes and JSON output. Each trial used a fresh analysis cache. The CUDA compilation cache persisted between runs.

| Input | M3 Pro CPU | M3 Pro Metal | Ryzen 7 5800X CPU | RTX 3080 Ti CUDA |
|---|---:|---:|---:|---:|
| 180 s generated | 0.309 | 0.345 | 0.629 | 1.859 |
| 600 s generated | 0.654 | 0.544 | 1.512 | 2.191 |
| 198 s piano | 0.190 | 0.197 | 0.553 | 1.656 |
| 10 piano files, 33 min | 1.041 | 0.714 | 2.625 | 2.681 |
| 20 piano files, 66 min | — | — | 4.907 | 3.670 |

The very first GPU runs on the 180 s fixture took 0.750 s on Metal and 5.101 s on CUDA, including kernel compilation. Launch costs can dominate short jobs. The 33-minute batch took 31% less time on Metal and came out roughly even on CUDA. The 66-minute batch took 25% less time on CUDA. These observations are specific to the tested hardware, file formats and runtime versions.

The piano input is [MusicNet 2198](../real/manifest.csv), a public-domain Kimiko Ishizaka recording. The batch trials used distinct paths to the same recording with one analysis per path, alternating the order of CPU and GPU trials. The OS can reuse file data. These repetitions measure throughput and timing agreement on the same material. They do not expand the musical test set. The synthetic inputs were 48 kHz stereo PCM at 120 BPM with a continuous decay to exercise the spectral path.

## Warm detector

Median milliseconds over 11 alternating calls on the first 45 s of the piano recording. The samples were already decoded. GPU calls include transfers and synchronization when converting the result back to NumPy.

| Stage | M3 Pro CPU | Metal | Ryzen 7 5800X CPU | CUDA |
|---|---:|---:|---:|---:|
| Onset curves | 9.229 | 1.221 | 22.368 | 1.112 |
| Entire detector, including onset curves | 12.450 | 4.416 | 23.023 | 6.686 |

Each GPU pass applies the Hann window, takes a batched real FFT and reduces positive changes in log magnitudes into bass and broadband curves. Normalization, tempo scoring and beat alignment stay on the CPU. The existing isolated-click shortcut skips the FFT entirely. We verified the MLX stream on Metal and device-resident CuPy FFT inputs and outputs on CUDA. Compiling the MLX calculation reduced some warm timings but added about 1.8 seconds to first use, so the implementation uses eager execution.

Raw and quantized timestamps matched exactly across the tested CLI inputs. The longest batch contained 6,400 raw and 6,480 grid events. Normalized spectral values differed slightly, as expected with different FFTs and reductions. Borderline peaks and ambiguous rhythms could still produce different markers on other tracks.

## Memory and environment

- Apple M3 Pro, macOS 27.2, native Python 3.12.13 and MLX 0.33.0. At 600 seconds, peak RSS was 70.7 MiB on CPU and 90.3 MiB on Metal. Peak active MLX allocations reached 29.1 MiB. The Mac was doing other work, so these trials ran at lower priority.
- Windows 11, Ryzen 7 5800X, RTX 3080 Ti, driver 610.88, Python 3.12.11 and CuPy 14.3.0. Peak process working set on the same input was 67.1 MiB on CPU and 505.3 MiB on CUDA. Releasing the complex FFT result earlier reduced the retained CuPy device pool from 48.4 to 36.3 MiB in a follow-up test. The pool excludes other GPU memory usage.
- Both machines used NumPy 2.5.5, PyAV 19.1.0 and soxr 1.2.0. Tests used one BLAS thread. Memory measurements were separate from the timing runs. Compare CPU and GPU within each machine.

The tables report the original GPU implementation before the array-lifetime adjustment. All four CUDA fixtures, including an additional noisy pulse train, retained identical results with that adjustment. A separate CuPy 14.3.0 trial with `CUPY_ACCELERATORS=cub` set before process startup reduced peak working set on the piano recording from 504 to 438 MiB. The 10-file CUDA median fell from 2.61 to 2.21 s in that trial. OpenBeat leaves this process-wide setting to the caller.

## Reproduce

Start from a source installation with the corresponding Pulse extra. Set `OPENBLAS_NUM_THREADS=1`, and on Mac also set `VECLIB_MAXIMUM_THREADS=1` and `OMP_NUM_THREADS=1`. Use a local recording or omit both `--audio` and `--batch` for the generated inputs only. The script uses temporary hard links for batch paths, falling back to separate copies across filesystems.

```sh
python benchmarks/stack/pulse_gpu.py metal --audio music/ishizaka/2198.wav --batch 10
python benchmarks/stack/pulse_gpu.py cuda --audio music/ishizaka/2198.wav --batch 20
```

Each run prints individual CLI times and warm medians. The script checks counts, output stability and event placement within one 22,050 Hz sample. The original batch verification also compared all analysis fields.
