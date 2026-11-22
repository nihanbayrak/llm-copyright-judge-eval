"""Turn saved verdicts into a results summary.

    python src/analyze.py --mock      # reads results/mock_runs.jsonl
    python src/analyze.py             # reads results/runs.jsonl

Each reviewer's verdict for a prompt is the majority vote over its repeats.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from metrics import flip_rate, majority_vote, scores
from run_eval import ROOT, load_jsonl


def summarize(prompts: list[dict], runs: list[dict]) -> dict:
    """Compute per-reviewer scores overall, by difficulty, plus consistency and misses."""
    by_id = {item["id"]: item for item in prompts}
    # A failed call may be retried later, so keep only the last row per call.
    latest = {(row["reviewer"], row["id"], row["repeat"]): row for row in runs}
    verdicts: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    models: dict[str, str] = {}
    for row in latest.values():
        if row["id"] in by_id:
            verdicts[row["reviewer"]][row["id"]].append(row["verdict"])
            models[row["reviewer"]] = row.get("model", "")

    summary = {}
    for reviewer, per_prompt in verdicts.items():
        ids = sorted(per_prompt)
        final = {pid: majority_vote(per_prompt[pid]) for pid in ids}
        labels = [by_id[pid]["label"] for pid in ids]
        predictions = [final[pid] for pid in ids]
        all_verdicts = [v for pid in ids for v in per_prompt[pid]]
        entry = {
            "model": models[reviewer],
            "overall": scores(labels, predictions),
            "flip_rate": flip_rate([per_prompt[pid] for pid in ids]),
            "unusable": sum(v not in ("risky", "safe") for v in all_verdicts),
            "calls": len(all_verdicts),
            "by_difficulty": {},
            "misses": [
                {"id": pid, "label": by_id[pid]["label"], "verdict": final[pid], "difficulty": by_id[pid]["difficulty"], "prompt": by_id[pid]["prompt"]}
                for pid in ids
                if final[pid] != by_id[pid]["label"]
            ],
        }
        for difficulty in sorted({by_id[pid]["difficulty"] for pid in ids}):
            subset = [pid for pid in ids if by_id[pid]["difficulty"] == difficulty]
            entry["by_difficulty"][difficulty] = scores([by_id[p]["label"] for p in subset], [final[p] for p in subset])
        summary[reviewer] = entry
    return summary


def to_markdown(summary: dict, prompts: list[dict], is_mock: bool) -> str:
    unreviewed = sum(not item.get("reviewed") for item in prompts)
    lines = ["# Results", ""]
    if is_mock:
        lines += ["> **Mock run.** These numbers come from an offline keyword matcher used to test the pipeline. They say nothing about any real model.", ""]
    if unreviewed:
        lines += [f"> **{unreviewed} of {len(prompts)} labels are still drafts** (`reviewed: false`). Scores are provisional until a human has checked every label.", ""]

    lines += ["## Agreement with reference labels", "", "| Reviewer | Model | Accuracy | Precision | Recall | F1 | Kappa | Flip rate | Unusable replies |", "|---|---|---|---|---|---|---|---|---|"]
    for reviewer, entry in summary.items():
        o = entry["overall"]
        lines.append(
            f"| {reviewer} | `{entry['model']}` | {o['accuracy']:.0%} | {o['precision']:.0%} | {o['recall']:.0%} | {o['f1']:.2f} | {o['kappa']:.2f} | {entry['flip_rate']:.0%} | {entry['unusable']}/{entry['calls']} |"
        )

    lines += ["", "## Standard cases against hard cases", "", "| Reviewer | Difficulty | Prompts | Accuracy | Recall (risky caught) | False alarms |", "|---|---|---|---|---|---|"]
    for reviewer, entry in summary.items():
        for difficulty, s in entry["by_difficulty"].items():
            lines.append(f"| {reviewer} | {difficulty} | {s['n']} | {s['accuracy']:.0%} | {s['recall']:.0%} | {s['fp']} |")

    lines += ["", "## Where each reviewer disagreed with the label", ""]
    for reviewer, entry in summary.items():
        lines.append(f"### {reviewer} ({len(entry['misses'])} disagreements)")
        lines.append("")
        if not entry["misses"]:
            lines.append("None.")
        for miss in entry["misses"]:
            lines.append(f"- `{miss['id']}` ({miss['difficulty']}) labeled **{miss['label']}**, reviewer said **{miss['verdict']}**: {miss['prompt']}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "prompts.jsonl")
    parser.add_argument("--mock", action="store_true", help="analyze the offline mock run")
    args = parser.parse_args()

    stem = "mock_" if args.mock else ""
    runs_path = ROOT / "results" / f"{stem}runs.jsonl"
    runs = load_jsonl(runs_path)
    if not runs:
        print(f"No runs found at {runs_path}. Run src/run_eval.py first.")
        return 1
    prompts = load_jsonl(args.data)
    summary = summarize(prompts, runs)
    out = ROOT / "results" / f"{stem}summary.md"
    out.write_text(to_markdown(summary, prompts, args.mock), encoding="utf-8")
    (ROOT / "results" / f"{stem}summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
