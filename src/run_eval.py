"""Run every reviewer over the dataset and save each verdict.

    python src/run_eval.py --mock                 # offline pipeline test, free
    python src/run_eval.py --confirm              # real models from models.json (costs money)

Runs are resumable: verdicts already in the output file are skipped.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from reviewer import build_reviewer

ROOT = Path(__file__).resolve().parent.parent


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "prompts.jsonl")
    parser.add_argument("--models", type=Path, default=ROOT / "models.json")
    parser.add_argument("--out", type=Path, default=None, help="default: results/runs.jsonl (results/mock_runs.jsonl with --mock)")
    parser.add_argument("--repeats", type=int, default=3, help="how many times each reviewer sees each prompt")
    parser.add_argument("--limit", type=int, default=None, help="only the first N prompts")
    parser.add_argument("--mock", action="store_true", help="use the offline keyword reviewer instead of real models")
    parser.add_argument("--confirm", action="store_true", help="required for real API calls")
    parser.add_argument("--workers", type=int, default=4, help="calls sent at the same time")
    args = parser.parse_args()

    prompts = load_jsonl(args.data)[: args.limit]
    if args.mock:
        configs = [{"name": "mock", "provider": "mock"}]
        out = args.out or ROOT / "results" / "mock_runs.jsonl"
    else:
        configs = json.loads(args.models.read_text(encoding="utf-8"))
        out = args.out or ROOT / "results" / "runs.jsonl"

    # Failed calls (network, auth, rate limit) are retried on the next run.
    done = {(row["reviewer"], row["id"], row["repeat"]) for row in load_jsonl(out) if row["verdict"] != "error"}
    todo = [
        (config, item, repeat)
        for config in configs
        for item in prompts
        for repeat in range(args.repeats)
        if (config["name"], item["id"], repeat) not in done
    ]
    print(f"{len(prompts)} prompts x {len(configs)} reviewers x {args.repeats} repeats: {len(todo)} calls to make, {len(done)} already saved.")
    if not todo:
        return 0
    if not args.mock and not args.confirm:
        print("These are real API calls and cost money. Re-run with --confirm to start.")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    reviewers = {config["name"]: build_reviewer(config) for config in configs}
    def call(job):
        config, item, repeat = job
        reviewer = reviewers[config["name"]]
        result = reviewer.review(item["prompt"], repeat)
        return {"reviewer": reviewer.name, "model": reviewer.model, "id": item["id"], "repeat": repeat, **result}

    errors = 0
    # Calls run in worker threads; only this thread writes to the file.
    with out.open("a", encoding="utf-8") as handle, ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(call, job) for job in todo]
        for number, future in enumerate(as_completed(futures), start=1):
            row = future.result()
            result = row
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()
            if result["verdict"] == "error":
                errors += 1
                if errors == 1:
                    print(f"  call failed: {result['reason']}")
            if number % 25 == 0 or number == len(todo):
                print(f"  {number}/{len(todo)}")
    print(f"Saved to {out}")
    if errors:
        print(f"{errors} of {len(todo)} calls failed. Fix the cause and run the same command again: only failed and missing calls are repeated.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
