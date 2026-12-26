# Beat This! small0 export

[Export script](export_model.py) · [Runtime](../../openbeat/ort_beats.py) · [Timing](results.csv) · [Parity](parity.csv) · [Exploratory runs](sweep.csv)

The exporter converts the [Beat This! small0 checkpoint](https://github.com/CPJKU/beat_this) to a 9,128,231-byte model in the tested environment. It traces a batch of one and dynamic time. It uses ONNX Runtime's MultiHeadAttention and interleaved RotaryEmbedding operators, so an arbitrary ONNX backend may fail to load the model. The filter bank travels as model metadata. The inference path uses NumPy 2 FFT and no Torch imports. The export does require Torch.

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

## NVIDIA verification

Use a fresh runtime environment with `python -m pip install '.[cuda]'` from the repository root. Run `python benchmarks/onnx/check_cuda.py path/to/small0.onnx` on the exported model. The check compares logits and exact peak times across 13 generated signals, including durations around the 1,100-frame window boundaries. It times nine warmed calls for each backend. The model can abstain or miss clicks, so this tests numerical agreement and speed only.

On a Windows RTX 3080 Ti (12 GB, driver 610.88) with a Ryzen 7 5800X, the initial profile recorded 1,557 CUDA kernel events, including matrix multiplications, rotary embeddings, attention and convolutions. ORT also used CPU kernels. ONNX Runtime GPU 1.32.0 used CUDA runtime 13.5.76 and cuDNN 9.29.0.40. The runtime preloads the NVIDIA wheel libraries for Windows and disables TF32. With TF32 enabled one downbeat crossed the detection threshold at 44.02 seconds. FP32 matched all 13 probes with a maximum absolute logit difference below 0.000023. A clean install of the final CUDA extra required no manual library or PATH changes. For a predecoded 45-second signal, median warm time across nine calls was 44.78 ms on GPU and 721.32 ms on CPU. The standalone CLI took 1.71 s on CUDA, 1.35 s on CPU and 1.37 s on auto in one fresh process per mode with separate empty caches. Auto chose CUDA. All three returned byte-identical JSON. These short-clip results illustrate why reusing the initialized model with `--also` matters.

## CPU measurements

Fresh process per backend on one 4-vCPU Linux Boat VM reporting AMD EPYC 9355P. Each process ran 15, 45 and 180 seconds of predecoded mono samples in that order. Balanced windows cap usable frames at 800 plus six context frames on each side. A 1,488-frame setting still uses balanced slicing, so it does not reproduce upstream fixed-window overlap. Each backend uses two threads. Timings include spectrogram, model and postprocessing. Values below are medians after excluding the first of four trials per length. RSS is cumulative process peak, including test samples.

| Audio | Torch warm | ONNX warm | Torch peak | ONNX peak |
|---|---:|---:|---:|---:|
| 15 s | 391 ms | 215 ms | 373 MiB | 204 MiB |
| 45 s | 1,068 ms | 658 ms | 380 MiB | 215 MiB |
| 180 s | 3,480 ms | 2,472 ms | 453 MiB | 242 MiB |

Setup after NumPy import and before the first inference took 1.155 s with Torch and 0.125 s with ONNX Runtime using cached weights. This excludes interpreter startup, decoding, downloads, CLI, result caching and Resolve. The 180-second probe runs the entire array directly through the runtime. An application using overlapping 45-second blocks should measure separately.

Exploratory changes included separate rotary arithmetic, SciPy FFT, disabling the memory arena and memory patterns, and four threads. Some sweep runs shared CPU time with other checks. The final comparison above was sequential. Retain two threads and default memory arena settings for now. Other CPUs and operating systems need separate validation.
