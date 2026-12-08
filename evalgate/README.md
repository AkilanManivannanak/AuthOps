# authops-eval

A reusable evaluation gate for LLM extraction and agent outputs. It scores model predictions against a labelled gold set, field by field, and fails your CI job when quality drops. It is the same evaluation AuthOps uses to decide what can be auto-submitted and what needs human review, packaged so any repo can use it.

No dependencies: it runs on the standard Python that ships with GitHub runners.

## Use it in a workflow

```yaml
- uses: AkilanManivannanak/AuthOps@v1
  with:
    gold: eval/gold.jsonl
    predictions: eval/predictions.jsonl
    min-accuracy: "0.95"
    max-unsupported: "0"
    baseline: eval/last-report.json
    max-drop: "0.01"
```

The job fails when any gate fails, and the run's summary page shows the metrics, a per-field table and every wrong value the model presented as fact.

## Or run it locally

```bash
python evalgate/authops_eval.py --gold gold.jsonl --predictions preds.jsonl --min-accuracy 0.95
```

Exit code 0 means every gate passed, 1 means a gate failed, and 2 means the input was invalid.

## Input format

JSON Lines, one record per line, in both files:

```json
{"id": "doc-001", "fields": {"member_id": "W123", "cpt_codes": ["97110"], "start_date": "2026-12-01"}}
```

A prediction abstains on a field by leaving it out or setting it to `null`. When the gold value is also `null`, abstaining is correct.

## Metrics

| Metric | Meaning |
|---|---|
| accuracy | correct / all fields (an abstention is not correct) |
| precision | correct / answered fields: how far to trust what the model fills in |
| coverage | answered / all fields |
| silent error | answered but wrong / all fields: wrong values presented as fact |

Matching ignores formatting noise but not content: `PA 55120` matches `PA-55120`, `12/01/2026` matches `2026-12-01`, and list order does not matter. `M54.5` does not match `M54.50`.

## Gates

| Input | Fails when |
|---|---|
| `min-accuracy` | accuracy is below it |
| `max-silent-error` | the share of wrong values presented as fact is above it |
| `max-unsupported` | the count of wrong values presented as fact is above it |
| `baseline` + `max-drop` | accuracy falls more than `max-drop` below the previous report |

Outputs: `accuracy`, `silent-error`, `unsupported`, `passed`.
