"""Tests for the reusable authops-eval gate (evalgate/authops_eval.py)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "evalgate" / "examples"
spec = importlib.util.spec_from_file_location("authops_eval", ROOT / "evalgate" / "authops_eval.py")
ae = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ae)


def run(tmp_path, preds, *extra):
    report = tmp_path / "r.json"
    code = ae.main(["--gold", str(EX / "gold.jsonl"), "--predictions", str(EX / preds),
                    "--report", str(report), *extra])
    return code, json.loads(report.read_text())


def test_formatting_noise_is_not_an_error(tmp_path):
    code, r = run(tmp_path, "predictions_good.jsonl", "--min-accuracy", "1", "--max-unsupported", "0")
    assert code == 0 and r["passed"]
    assert r["overall"]["accuracy"] == 1.0 and r["overall"]["unsupported"] == 0


def test_regression_fails_every_gate(tmp_path):
    _, base = run(tmp_path, "predictions_good.jsonl")
    (tmp_path / "base.json").write_text(json.dumps(base))
    code, r = run(tmp_path, "predictions_regressed.jsonl", "--min-accuracy", "0.95",
                  "--max-unsupported", "0", "--baseline", str(tmp_path / "base.json"), "--max-drop", "0.01")
    assert code == 1 and not r["passed"]
    assert r["overall"]["unsupported"] == 6
    assert len(r["failed_gates"]) == 3


def test_abstention_is_not_a_silent_error(tmp_path):
    _, r = run(tmp_path, "predictions_regressed.jsonl")
    dob = r["fields"]["patient_dob"]
    assert dob["accuracy"] == 0.5 and dob["silent_error"] == 0.0 and dob["coverage"] == 0.5


def test_correct_null_counts_as_answered():
    r = ae.evaluate({"a": {"end_date": None}}, {"a": {"end_date": None}})
    assert r["overall"]["accuracy"] == 1.0 and r["overall"]["coverage"] == 1.0


def test_values_match_rules():
    assert ae.values_match("pa 55120", "PA-55120")
    assert ae.values_match(["97140", "97110"], ["97110", "97140"])
    assert ae.values_match("12/01/2026", "2026-12-01")
    assert not ae.values_match("M54.5", "M54.50")
    assert not ae.values_match(True, False)
    assert not ae.values_match("18", 8)


def test_bad_input_exits_2(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": "x"}\n')
    assert ae.main(["--gold", str(bad), "--predictions", str(bad), "--report", str(tmp_path / "r.json")]) == 2
