# LoRA fine-tuning results (held-out golden set)

Model: `mlx-community/Qwen2.5-1.5B-Instruct-4bit`  |  Test: 60 held-out documents, 660 fields, scored by authops-eval

| Metric | base | lora |
|---|---|---|
| Field accuracy | 82.4% | 94.1% |
| Precision | 91.1% | 94.2% |
| Silent error | 8.0% (53 values) | 5.8% (38 values) |
| Accuracy, clean docs | 85.9% | 99.1% |
| Accuracy, scan docs | 86.8% | 98.6% |
| Accuracy, fax docs | 74.6% | 84.5% |
| Valid JSON | 100.0% | 100.0% |
| Latency mean / p95 (s) | 2.392 / 2.818 | 2.154 / 2.618 |
| Generation tokens/s | 86.4 | 84.8 |

LoRA: rank 8, 16 layers, 400 iters, lr 0.0001, trained on 144 docs.
