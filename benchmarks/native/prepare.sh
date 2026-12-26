#!/usr/bin/env bash
# Generate temporary, isolated copies with a single substitution in the detector.
set -eu
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
cp ../real/fast.py "$folder/fast.py"
{
  echo 'from features import features'
  sed -e 's/def detect_fast(samples, sr=22050):/def detect_fast(samples, sr=22050, mode="chunk", block=128):/' \
    -e '/^    frames = /,/^    total = delta.mean/c\    bass, total = features(samples, mode, block)' ../real/fast.py
} > "$folder/patched.py"
PYTHONPATH="$folder" python detector_check.py
