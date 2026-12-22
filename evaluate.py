"""
Step 3: grade the LLM against the ground truth.

Measures, for each prompt version:
  - accuracy of each field (title, price, rating...)
  - exact-match rate (all 6 fields correct)
  - failure rate (no valid answer even after retries)
  - average attempts, tokens and seconds per page
and lists the mistakes so you can see WHY the model failed.

Run:
  python evaluate.py v1 v2
Writes results/report.md
"""

import json
import sys
from pathlib import Path

from common import FIELDS


def normalize(value):
    """Make values comparable: ignore case and extra spaces, round prices."""
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    if isinstance(value, float):
        return round(value, 2)
    return value


def same(expected, got):
    if isinstance(expected, float) and isinstance(got, (int, float)):
        return abs(expected - got) < 0.005
    return normalize(expected) == normalize(got)


def score(truth, predictions):
    by_file = {p["file"]: p for p in predictions["items"]}
    n = len(truth)
    correct = {field: 0 for field in FIELDS}
    exact, failed, attempts, tokens, seconds = 0, 0, 0, 0, 0.0
    mistakes = []

    for item in truth:
        p = by_file.get(item["file"], {"prediction": None, "attempts": 0, "tokens": 0, "seconds": 0})
        attempts += p["attempts"]
        tokens += p["tokens"]
        seconds += p.get("seconds", 0)
        pred = p["prediction"]
        if pred is None:
            failed += 1
            continue
        all_ok = True
        for field in FIELDS:
            if same(item[field], pred.get(field)):
                correct[field] += 1
            else:
                all_ok = False
                mistakes.append((item["file"], field, item[field], pred.get(field)))
        exact += all_ok

    return {
        "n": n,
        "field_accuracy": {f: correct[f] / n for f in FIELDS},
        "exact_match": exact / n,
        "failed": failed / n,
        "avg_attempts": attempts / n,
        "avg_tokens": tokens / n,
        "avg_seconds": seconds / n,
        "mistakes": mistakes,
    }


def pct(x):
    return f"{x * 100:.0f}%"


def main(versions):
    truth = json.loads(Path("data/ground_truth.json").read_text(encoding="utf-8"))
    results, models = {}, {}
    for v in versions:
        predictions = json.loads(Path(f"results/predictions_{v}.json").read_text(encoding="utf-8"))
        truth_subset = [t for t in truth if t["file"] in {p["file"] for p in predictions["items"]}]
        results[v] = score(truth_subset, predictions)
        models[v] = predictions["model"]

    lines = ["# LLM extraction results", ""]
    lines.append("| Metric | " + " | ".join(versions) + " |")
    lines.append("|---|" + "---|" * len(versions))
    lines.append("| Model | " + " | ".join(models[v] for v in versions) + " |")
    lines.append("| Pages | " + " | ".join(str(results[v]["n"]) for v in versions) + " |")
    for field in FIELDS:
        lines.append(f"| {field} accuracy | " + " | ".join(pct(results[v]["field_accuracy"][field]) for v in versions) + " |")
    lines.append("| **All fields correct** | " + " | ".join(f"**{pct(results[v]['exact_match'])}**" for v in versions) + " |")
    lines.append("| No valid answer | " + " | ".join(pct(results[v]["failed"]) for v in versions) + " |")
    lines.append("| Avg attempts | " + " | ".join(f"{results[v]['avg_attempts']:.2f}" for v in versions) + " |")
    lines.append("| Avg tokens | " + " | ".join(f"{results[v]['avg_tokens']:.0f}" for v in versions) + " |")
    lines.append("| Avg seconds | " + " | ".join(f"{results[v]['avg_seconds']:.1f}" for v in versions) + " |")

    for v in versions:
        lines += ["", f"## Mistakes with prompt {v} (first 15)", ""]
        mistakes = results[v]["mistakes"][:15]
        if not mistakes:
            lines.append("None.")
        for file, field, expected, got in mistakes:
            lines.append(f"- `{Path(file).name}` {field}: expected `{expected}`, got `{got}`")

    report = "\n".join(lines)
    Path("results/report.md").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("\nSaved results/report.md")


if __name__ == "__main__":
    main(sys.argv[1:] or ["v1", "v2"])
