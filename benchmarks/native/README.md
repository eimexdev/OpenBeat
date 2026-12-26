# Blood spectral flux experiment

The experimental [steady pulse detector](../real/fast.py) materializes every overlapping frame and spectrum. Processing bounded blocks and carrying the last two spectra into each new block saves most of the memory. [Blood](flux.blood) handles Hann window multiplication and accumulates rectified spectral differences directly into the bass and total onset curves. The FFT remains in SciPy and the logarithm in NumPy. No trained model, detector threshold or event placement rules changed.

## Measurements

One small Linux Boat VM reporting AMD EPYC 9355P, 2 vCPU and 4 GB RAM, Python 3.12.3, NumPy 2.5.5, SciPy 1.18.1, pyFFTW 0.15.1, Blood 0.0.23 and clang 18. Single-threaded transforms, OPENBLAS_NUM_THREADS=1. [Run log](results.txt).

| Path | 180 s feature extraction | 24 s complete detector | 600 s feature process peak RSS |
|---|---:|---:|---:|
| Full array baseline | 101.44 ms | 13.23 ms | 920 MiB |
| Chunked SciPy + NumPy | 63.64 ms | 10.64 ms | 123 MiB |
| Chunked SciPy + Blood | 45.65 ms | 8.08 ms | 121 MiB |

- Feature times use medians over five timed measurements after a warmup on seeded noise with impulses. The sweep compared blocks of 32, 128 and 512 frames. The table uses 128 frames for chunked NumPy and 512 for Blood. Substituting FFTW did not improve the fastest 180 s time. Each RSS result is one separate process with 512-frame blocks, including imports and audio input. The baseline ignores block size. Work buffers are bounded, but input and result arrays still grow with duration.
- The full detector comparison used float32 copies of all 106 [generated rhythm and control inputs](probes.py), with rotating run order and one observation per clip per path. All 5,002 marker timestamps matched exactly. In separate feature checks including block boundaries the maximum absolute difference for the Blood + SciPy path was 1.2e-7. Reordered floating point sums can still change borderline detector decisions. Marker parity here does not establish musical accuracy.
- These timings start with decoded mono samples. No file I/O, resampling, cold Python import, model inference or Resolve interaction is included. They apply to the experimental fast detector only. Only Linux x86-64 was tested. Use the chunked NumPy implementation as the portable option. Treat Blood as an optional accelerator pending independent recordings, additional CPU architectures, native packaging and ABI checks.

## Run on an isolated worker

Install the [Blood 0.0.23 toolchain](https://github.com/anomalyco/blood/releases/tag/v0.0.23) with clang 18 and put it on PATH. From this directory use the following commands.

```sh
uv venv --python 3.12
source .venv/bin/activate
uv pip install numpy==2.5.5 scipy==1.18.1 pyfftw==0.15.1
export OPENBLAS_NUM_THREADS=1
blood check
blood lint
blood build flux --release --emit cdylib --emit-header flux.h -o libflux.so
python measure.py
for seconds in 180 600; do
  for mode in base chunk blood-window; do
    python measure.py "$mode" "$seconds" 512
  done
done
bash prepare.sh
```

The last script makes a temporary detector copy and replaces only its spectral stage. The portable implementation shipped in OpenBeat uses different window and hop sizes. Applying these results to that implementation would require another parity test and native builds for each supported platform.
