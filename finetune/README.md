# LoRA fine-tuning: a small open model for AuthOps field extraction

Does a parameter-efficient fine-tune of a 1.5B open model close the gap on
prior-authorization field extraction, and what does it cost in latency?

* **Data.** 160 labelled AuthOps documents (treatment plans, approval and denial
  letters; clean, scanned and faxed) for training (144) and validation (16).
  The 60-document golden set is held out and only used for the final test.
  Inputs are Tesseract OCR text of each page; targets are the ground-truth field JSON.
* **Model.** `Qwen2.5-1.5B-Instruct`, 4-bit, QLoRA with MLX (rank 8, 16 layers,
  loss masked to the JSON answer only). Config: `lora_config.yaml`.
* **Evaluation.** Base model and LoRA model run on the same held-out set and are
  scored by [authops-eval](../evalgate) (accuracy, precision, silent error),
  broken down by clean / scan / fax.

```bash
python3 finetune/build_dataset.py   # OCR + splits (already built in finetune/data)
bash finetune/run.sh                # baseline, train, LoRA predictions, scoring
```

Results land in [RESULTS.md](RESULTS.md); raw outputs in `results/`.
