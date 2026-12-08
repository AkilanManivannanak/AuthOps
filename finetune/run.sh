#!/usr/bin/env bash
# One-shot LoRA experiment for AuthOps. Run on an Apple Silicon Mac, from the repo root:
#   bash finetune/run.sh
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL="mlx-community/Qwen2.5-1.5B-Instruct-4bit"

if [ "$(uname -m)" != "arm64" ]; then echo "Needs an Apple Silicon Mac (MLX)."; exit 1; fi
if [ ! -d finetune/.venv ]; then
  python3 -m venv finetune/.venv
  finetune/.venv/bin/pip install -q --upgrade pip
  finetune/.venv/bin/pip install -q "mlx-lm==0.32.2" pyyaml
fi
PY=finetune/.venv/bin/python

echo "== 1/4 baseline (no fine-tuning) on 60 held-out docs"
$PY finetune/predict.py --model "$MODEL" --split test --out finetune/results/base
echo "== 2/4 LoRA training"
$PY -m mlx_lm lora -c finetune/lora_config.yaml 2>&1 | tee finetune/results/train.log
echo "== 3/4 LoRA model on the same 60 held-out docs"
$PY finetune/predict.py --model "$MODEL" --adapter finetune/adapters --split test --out finetune/results/lora
echo "== 4/4 scoring with authops-eval"
$PY finetune/compare.py
echo "Done. Results in finetune/RESULTS.md"
