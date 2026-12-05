#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
git lfs pull
python -m ocr253.archive
python -m ocr253.experiments doctor
python -m unittest discover -s tests -v
python -m ocr253.experiments prepare --dataset all
python -m ocr253.experiments run --study main --dataset all --split eval --out results/main --workers "${ECE253_WORKERS:-4}"
python -m ocr253.experiments verify --results results/main/results.csv --strict-reference
python -m ocr253.experiments run --study controls --dataset all --split eval --out results/controls --workers "${ECE253_WORKERS:-4}"
python -m ocr253.experiments verify --results results/controls/results.csv --strict-reference
