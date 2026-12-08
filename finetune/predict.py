"""Run a model (optionally with a LoRA adapter) over a split and write
authops-eval predictions plus latency stats.

Usage:
  python finetune/predict.py --model M --split test --out finetune/results/base
  python finetune/predict.py --model M --adapter finetune/adapters --split test --out finetune/results/lora
"""
import argparse
import json
import re
import statistics
import time
from pathlib import Path

from mlx_lm import load, stream_generate

DATA = Path(__file__).resolve().parent / "data"


def parse_json(text: str):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--split", default="test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-tokens", type=int, default=320)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model, tok = load(args.model, adapter_path=args.adapter)
    rows = [json.loads(line) for line in open(DATA / f"{args.split}.jsonl")]
    meta = [json.loads(line) for line in open(DATA / f"{args.split}_meta.jsonl")]

    lat, gen_tps, valid = [], [], 0
    with open(out / "predictions.jsonl", "w") as f, open(out / "raw.jsonl", "w") as raw:
        for i, (r, m) in enumerate(zip(rows, meta), 1):
            prompt = tok.apply_chat_template(r["messages"][:2], add_generation_prompt=True, tokenize=False)
            t0, text, last = time.perf_counter(), "", None
            for resp in stream_generate(model, tok, prompt, max_tokens=args.max_tokens):
                text += resp.text
                last = resp
            lat.append(time.perf_counter() - t0)
            if last is not None:
                gen_tps.append(last.generation_tps)
            fields = parse_json(text)
            valid += fields is not None
            f.write(json.dumps({"id": m["id"], "fields": fields or {}}) + "\n")
            raw.write(json.dumps({"id": m["id"], "condition": m["condition"], "output": text}) + "\n")
            print(f"[{i}/{len(rows)}] {m['id']} {lat[-1]:.2f}s json={'ok' if fields else 'BAD'}", flush=True)

    stats = {
        "model": args.model, "adapter": args.adapter, "split": args.split, "n_docs": len(rows),
        "valid_json_rate": round(valid / len(rows), 4),
        "latency_s_mean": round(statistics.mean(lat), 3),
        "latency_s_p95": round(sorted(lat)[max(0, int(0.95 * len(lat)) - 1)], 3),
        "generation_tokens_per_s": round(statistics.mean(gen_tps), 1) if gen_tps else None,
    }
    json.dump(stats, open(out / "stats.json", "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
