#!/usr/bin/env python3
"""authops-eval: a reusable evaluation gate for LLM extraction and agent outputs.

Compares model predictions with a labelled gold set, field by field, and fails the
build when quality drops. Standard library only, so it runs on any CI runner with
no install step.

Metrics (the same ones AuthOps uses to decide auto-submit vs human review):
  accuracy      correct / all fields (an abstention counts as not correct)
  precision     correct / answered fields (how far to trust what the model fills in)
  coverage      answered / all fields
  silent_error  answered-but-wrong / all fields (wrong values presented as fact)

A prediction abstains on a field by leaving it out or setting it to null. When the
gold value is null too, abstaining is the correct answer.

Input files are JSON Lines, one record per line:
  {"id": "doc-001", "fields": {"member_id": "W123", "cpt_codes": ["97110"]}}

Usage:
  python authops_eval.py --gold gold.jsonl --predictions preds.jsonl \\
      --min-accuracy 0.95 --max-silent-error 0.01 --baseline last.json --max-drop 0.01
Exit code 0 when every gate passes, 1 when any gate fails, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%d %b %Y", "%b %d, %Y",
                "%B %d, %Y", "%Y/%m/%d")


def _norm_text(v) -> str:
    return re.sub(r"\s+", " ", str(v)).strip().casefold()


def _norm_id(v) -> str:
    return re.sub(r"[^0-9a-z]", "", _norm_text(v))


def _norm_date(v):
    s = str(v).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def values_match(pred, truth) -> bool:
    """Field comparison that ignores formatting noise but not content."""
    if truth is None:
        return pred is None
    if pred is None:
        return False
    if isinstance(truth, bool):
        yes, no = ("true", "1", "yes"), ("false", "0", "no")
        return _norm_text(pred) in (yes if truth else no)
    if isinstance(truth, list):
        p = pred if isinstance(pred, list) else [pred]
        return sorted(_norm_id(x) for x in p) == sorted(_norm_id(x) for x in truth)
    if isinstance(truth, (int, float)) and not isinstance(truth, bool):
        try:
            return float(pred) == float(truth)
        except (TypeError, ValueError):
            return False
    td, pd = _norm_date(truth), _norm_date(pred)
    if td is not None:
        return td == pd
    if _norm_text(pred) == _norm_text(truth):
        return True
    return _norm_id(pred) != "" and _norm_id(pred) == _norm_id(truth)


def load_jsonl(path: str) -> dict:
    records = {}
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{n}: invalid JSON ({exc.msg})") from None
            if "id" not in row or not isinstance(row.get("fields"), dict):
                raise ValueError(f"{path}:{n}: each line needs an 'id' and a 'fields' object")
            if row["id"] in records:
                raise ValueError(f"{path}:{n}: duplicate id {row['id']!r}")
            records[row["id"]] = row["fields"]
    return records


def evaluate(gold: dict, preds: dict) -> dict:
    tot = defaultdict(lambda: {"n": 0, "answered": 0, "correct": 0, "silent": 0})
    failures = []
    for rid, truth_fields in gold.items():
        pred_fields = preds.get(rid, {})
        for field, truth in truth_fields.items():
            pred = pred_fields.get(field)
            answered = pred is not None
            ok = values_match(pred, truth)
            if truth is None and pred is None:
                answered = True
            for key in ("all", f"field:{field}"):
                t = tot[key]
                t["n"] += 1
                t["answered"] += answered
                t["correct"] += ok
                t["silent"] += answered and not ok
            if answered and not ok:
                failures.append({"id": rid, "field": field, "expected": truth, "got": pred})

    def summarise(t):
        n = t["n"] or 1
        return {"n": t["n"], "accuracy": round(t["correct"] / n, 4),
                "precision": round(t["correct"] / t["answered"], 4) if t["answered"] else None,
                "coverage": round(t["answered"] / n, 4),
                "silent_error": round(t["silent"] / n, 4), "unsupported": t["silent"]}

    overall = summarise(tot["all"])
    fields = {k.split(":", 1)[1]: summarise(v) for k, v in sorted(tot.items()) if k != "all"}
    return {"overall": overall, "fields": fields,
            "missing_predictions": sorted(set(gold) - set(preds)),
            "unexpected_predictions": sorted(set(preds) - set(gold)),
            "silent_errors": failures}


def check_gates(result: dict, args, baseline) -> list:
    o, failed = result["overall"], []
    if o["accuracy"] < args.min_accuracy:
        failed.append(f"accuracy {o['accuracy']:.2%} is below the minimum {args.min_accuracy:.2%}")
    if o["silent_error"] > args.max_silent_error:
        failed.append(f"silent error {o['silent_error']:.2%} is above the maximum {args.max_silent_error:.2%}")
    if args.max_unsupported is not None and o["unsupported"] > args.max_unsupported:
        failed.append(f"{o['unsupported']} wrong values presented as fact (allowed {args.max_unsupported})")
    if baseline is not None:
        base = baseline.get("overall", baseline).get("accuracy")
        if base is not None and o["accuracy"] < base - args.max_drop:
            failed.append(f"accuracy fell from {base:.2%} to {o['accuracy']:.2%} "
                          f"(allowed drop {args.max_drop:.2%})")
    return failed


def markdown(result: dict, failed: list, baseline) -> str:
    o = result["overall"]
    status = "FAILED" if failed else "PASSED"
    lines = [f"## authops-eval: {status}", "",
             "| Metric | Value |", "|---|---|",
             f"| Fields scored | {o['n']} |",
             f"| Accuracy | {o['accuracy']:.2%} |",
             f"| Precision | {'n/a' if o['precision'] is None else format(o['precision'], '.2%')} |",
             f"| Coverage | {o['coverage']:.2%} |",
             f"| Silent error | {o['silent_error']:.2%} ({o['unsupported']} values) |"]
    if baseline is not None:
        base = baseline.get("overall", baseline).get("accuracy")
        if base is not None:
            lines.append(f"| Accuracy vs baseline | {o['accuracy'] - base:+.2%} |")
    lines += ["", "| Field | n | Accuracy | Silent error |", "|---|---|---|---|"]
    for name, f in result["fields"].items():
        lines.append(f"| {name} | {f['n']} | {f['accuracy']:.2%} | {f['silent_error']:.2%} |")
    if failed:
        lines += ["", "### Gates that failed"] + [f"- {m}" for m in failed]
    if result["silent_errors"]:
        lines += ["", "### Wrong values presented as fact (first 20)", "",
                  "| id | field | expected | got |", "|---|---|---|---|"]
        for e in result["silent_errors"][:20]:
            lines.append(f"| {e['id']} | {e['field']} | {e['expected']} | {e['got']} |")
    if result["missing_predictions"]:
        lines += ["", f"{len(result['missing_predictions'])} gold records had no prediction "
                      "(scored as abstentions)."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="authops-eval", description=__doc__.split("\n\n")[0])
    ap.add_argument("--gold", required=True, help="labelled JSONL file")
    ap.add_argument("--predictions", required=True, help="model output JSONL file")
    ap.add_argument("--min-accuracy", type=float, default=0.0)
    ap.add_argument("--max-silent-error", type=float, default=1.0)
    ap.add_argument("--max-unsupported", type=int, default=None,
                    help="maximum count of wrong values presented as fact")
    ap.add_argument("--baseline", default=None, help="report JSON from a previous run")
    ap.add_argument("--max-drop", type=float, default=0.0,
                    help="allowed accuracy drop versus the baseline")
    ap.add_argument("--report", default="authops-eval-report.json", help="where to write the JSON report")
    args = ap.parse_args(argv)

    try:
        gold, preds = load_jsonl(args.gold), load_jsonl(args.predictions)
        baseline = None
        if args.baseline and os.path.exists(args.baseline):
            with open(args.baseline, encoding="utf-8") as fh:
                baseline = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"authops-eval: {exc}", file=sys.stderr)
        return 2
    if not gold:
        print("authops-eval: the gold file has no records", file=sys.stderr)
        return 2

    result = evaluate(gold, preds)
    failed = check_gates(result, args, baseline)
    result["passed"], result["failed_gates"] = not failed, failed
    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, default=str)

    md = markdown(result, failed, baseline)
    print(md)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(md)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        o = result["overall"]
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"accuracy={o['accuracy']}\nsilent-error={o['silent_error']}\n"
                     f"unsupported={o['unsupported']}\npassed={str(not failed).lower()}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
