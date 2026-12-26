# Beat This! small0 CPU export

[Export script](export_model.py) · [Runtime](../../openbeat/ort_beats.py) · [Timing](results.csv) · [Parity](parity.csv) · [Exploratory runs](sweep.csv)

The exporter converts the [Beat This! small0 checkpoint](https://github.com/CPJKU/beat_this) to a 9,128,231-byte model in the tested environment. It traces a batch of one and dynamic time. It uses ONNX Runtime's CPU MultiHeadAttention and interleaved RotaryEmbedding operators, so an arbitrary ONNX backend may fail to load the model. The filter bank travels as model metadata. The inference path uses NumPy 2 FFT and no Torch imports. The export does require Torch.

Treat model files like code and use trusted sources. The initial export downloads the official checkpoint via beat-this. The tested small0 checkpoint had SHA-256 `6074be2c4d490c5f6101fcc374a1ec72ae93456e23bb6019783b849f5dc7d47b`. Weights are excluded from the repository. Check upstream terms before redistribution.

## Reproduce

On a Linux CPU worker from the repository root, create an isolated environment. The following package versions were tested together. The runtime uses onnxruntime, numpy and soxr. The other dependencies support the export and evaluation.

```bash
uv venv --python 3.12 .venv/export
source .venv/export/bin/activate
export PYTHONPATH=. OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2
uv pip install torch==2.16.0+cpu torchaudio==2.11.1+cpu --index-url https://download.pytorch.org/whl/cpu
uv pip install beat-this==1.1.0 onnxruntime==1.32.0 onnx==1.24.0 numpy==2.5.5 scipy==1.18.1 soxr==1.2.0 rotary-embedding-torch==0.9.2
python benchmarks/onnx/export_model.py .venv/small0.onnx
python -m unittest discover -s tests -p test_ort_runtime.py
for mode in parity torch ort; do
  python benchmarks/onnx/compare.py "$mode" .venv/small0.onnx
done
```

The legacy TorchScript exporter warns about shape tracing. We hold batch size and number of heads fixed and check multiple time lengths. Export checks beat logits on random spectrograms at 46, 132, 429 and 812 frames. The parity run checks both logit streams and exact peak times on seven synthetic pulse signals, including the first window boundary. The largest observed absolute logit discrepancy was 0.000031. Beat and downbeat positions agreed exactly. This tests conversion fidelity. The simple generated bursts can produce sparse or missed detections and do not establish musical accuracy.

## CPU measurements

Fresh process per backend on one 4-vCPU Linux Boat VM reporting AMD EPYC 9355P. Each process ran 15, 45 and 180 seconds of predecoded mono samples in that order. Balanced windows cap usable frames at 800 plus six context frames on each side. A 1,488-frame setting still uses balanced slicing, so it does not reproduce upstream fixed-window overlap. Each backend uses two threads. Timings include spectrogram, model and postprocessing. Values below are medians after excluding the first of four trials per length. RSS is cumulative process peak, including test samples.

| Audio | Torch warm | ONNX warm | Torch peak | ONNX peak |
|---|---:|---:|---:|---:|
| 15 s | 391 ms | 215 ms | 373 MiB | 204 MiB |
| 45 s | 1,068 ms | 658 ms | 380 MiB | 215 MiB |
| 180 s | 3,480 ms | 2,472 ms | 453 MiB | 242 MiB |

Setup after NumPy import and before the first inference took 1.155 s with Torch and 0.125 s with ONNX Runtime using cached weights. This excludes interpreter startup, decoding, downloads, CLI, result caching and Resolve. The 180-second probe runs the entire array directly through the runtime. An application using overlapping 45-second blocks should measure separately.

Exploratory changes included separate rotary arithmetic, SciPy FFT, disabling the memory arena and memory patterns, and four threads. Some sweep runs shared CPU time with other checks. The final comparison above was sequential. Retain two threads and default memory arena settings for now. Other CPUs and operating systems need separate validation.
