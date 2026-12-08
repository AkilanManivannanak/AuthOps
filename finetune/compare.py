"""Score base vs LoRA predictions with authops-eval and write finetune/RESULTS.md."""
import json, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evalgate"))
from authops_eval import evaluate, load_jsonl  # noqa: E402

FT = ROOT / "finetune"
gold = load_jsonl(FT / "data" / "test_gold.jsonl")
cond = {json.loads(l)["id"]: json.loads(l)["condition"] for l in open(FT / "data" / "test_meta.jsonl")}
runs = {name: FT / "results" / name for name in ("base", "lora") if (FT / "results" / name / "predictions.jsonl").exists()}

summary, lines = {}, ["# LoRA fine-tuning results (held-out golden set)", ""]
for name, d in runs.items():
    preds = load_jsonl(d / "predictions.jsonl")
    res = evaluate(gold, preds)
    stats = json.load(open(d / "stats.json"))
    by_cond = {}
    for c in ("clean", "scan", "fax"):
        ids = [i for i in gold if cond[i] == c]
        by_cond[c] = evaluate({i: gold[i] for i in ids}, {i: preds.get(i, {}) for i in ids})["overall"]["accuracy"]
    summary[name] = {"overall": res["overall"], "by_condition": by_cond, "stats": stats}
    json.dump(res, open(d / "eval_report.json", "w"), indent=2, default=str)

hdr = "| Metric | " + " | ".join(summary) + " |"
lines += [f"Model: `{next(iter(summary.values()))['stats']['model']}`  |  Test: {len(gold)} held-out documents, "
          f"{sum(len(v) for v in gold.values())} fields, scored by authops-eval", "", hdr,
          "|" + "---|" * (len(summary) + 1)]
def row(label, fn):
    lines.append(f"| {label} | " + " | ".join(fn(s) for s in summary.values()) + " |")
row("Field accuracy", lambda s: f"{s['overall']['accuracy']:.1%}")
row("Precision", lambda s: f"{s['overall']['precision']:.1%}" if s['overall']['precision'] is not None else "n/a")
row("Silent error", lambda s: f"{s['overall']['silent_error']:.1%} ({s['overall']['unsupported']} values)")
for c in ("clean", "scan", "fax"):
    row(f"Accuracy, {c} docs", lambda s, c=c: f"{s['by_condition'][c]:.1%}")
row("Valid JSON", lambda s: f"{s['stats']['valid_json_rate']:.1%}")
row("Latency mean / p95 (s)", lambda s: f"{s['stats']['latency_s_mean']} / {s['stats']['latency_s_p95']}")
row("Generation tokens/s", lambda s: str(s['stats']['generation_tokens_per_s']))
cfg = FT / "adapters" / "adapter_config.json"
if cfg.exists():
    c = json.load(open(cfg))
    lines += ["", f"LoRA: rank {c.get('lora_parameters', {}).get('rank')}, {c.get('num_layers')} layers, "
              f"{c.get('iters')} iters, lr {c.get('learning_rate')}, trained on {sum(1 for _ in open(FT/'data'/'train.jsonl'))} docs."]
(FT / "RESULTS.md").write_text("\n".join(lines) + "\n")
json.dump(summary, open(FT / "results" / "summary.json", "w"), indent=2)
print("\n".join(lines))
