"""Build the LoRA fine-tuning dataset from AuthOps' labelled documents.

Train/valid come from data/ (160 docs); the held-out test set is data/golden/
(60 docs the model never sees in training). Inputs are Tesseract OCR text of
each page image, the same signal the production pipeline sees; targets are the
ground-truth field JSON from the manifests.

Usage: python3 finetune/build_dataset.py   (run from the repo root)
"""
import json
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytesseract
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "finetune" / "data"
CACHE = ROOT / "finetune" / "ocr_cache_v2"

SYSTEM = ("You extract fields from prior-authorization documents. Reply with one JSON "
          "object only, using exactly these keys: {keys}. Use null for any field the "
          "document does not state. Never guess a value that is not in the text.")


def local(path: str) -> Path:
    # manifests store absolute Mac paths; resolve relative to this repo instead
    p = Path(path)
    i = p.parts.index("data")
    return ROOT.joinpath(*p.parts[i:])


def ocr_page(png: str) -> str:
    rel = local(png).relative_to(ROOT / "data")
    cache = CACHE / ("__".join(rel.with_suffix("").parts) + ".txt")  # dev and golden share file names
    if cache.exists():
        return cache.read_text()
    text = pytesseract.image_to_string(Image.open(local(png)))
    cache.write_text(text)
    return text


def example(doc: dict) -> dict:
    text = "\n".join(ocr_page(p) for p in doc["pages"]).strip()
    keys = ", ".join(doc["truth"].keys())
    return {
        "id": ("golden-" if "/golden/" in doc["pages"][0] else "") + doc["doc_id"],
        "doc_type": doc["doc_type"],
        "condition": doc["condition"],
        "messages": [
            {"role": "system", "content": SYSTEM.format(keys=keys)},
            {"role": "user", "content": f"Document type: {doc['doc_type']}\n\nOCR text:\n{text}"},
            {"role": "assistant", "content": json.dumps(doc["truth"])},
        ],
        "truth": doc["truth"],
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    dev = json.load(open(ROOT / "data" / "manifest.json"))
    gold = json.load(open(ROOT / "data" / "golden" / "manifest.json"))
    pages = sorted({p for d in dev + gold for p in d["pages"]})
    with ProcessPoolExecutor(int(os.environ.get("JOBS", os.cpu_count() or 2))) as ex:
        for i, _ in enumerate(ex.map(ocr_page, pages), 1):
            if i % 25 == 0:
                print(f"ocr {i}/{len(pages)}", flush=True)

    dev_ex = [example(d) for d in dev]
    random.Random(7).shuffle(dev_ex)
    n_valid = 16
    splits = {"train": dev_ex[n_valid:], "valid": dev_ex[:n_valid], "test": [example(d) for d in gold]}
    for name, rows in splits.items():
        with open(OUT / f"{name}.jsonl", "w") as f:  # mlx-lm reads the "messages" field
            for r in rows:
                f.write(json.dumps({"messages": r["messages"]}) + "\n")
        with open(OUT / f"{name}_meta.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps({k: r[k] for k in ("id", "doc_type", "condition")}) + "\n")
        print(name, len(rows))
    # gold file in authops-eval format for the held-out test set
    with open(OUT / "test_gold.jsonl", "w") as f:
        for r in splits["test"]:
            f.write(json.dumps({"id": r["id"], "fields": r["truth"]}) + "\n")


if __name__ == "__main__":
    sys.exit(main())
