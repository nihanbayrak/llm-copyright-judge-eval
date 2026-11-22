"""Score verdicts produced outside this harness (for example, pasted into a chat app).

    python src/score_external.py results/external/chatgpt_codex_session.jsonl

Input: one JSON object per line with "id", "verdict" and optionally "rule".
These are single runs with no repeats, so there is no flip rate, and the harness
cannot confirm which model answered or what else it could see.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from metrics import scores

ROOT = Path(__file__).resolve().parent.parent


def main(path: str) -> int:
    labels = {row["id"]: row for row in map(json.loads, (ROOT / "data" / "prompts.jsonl").open(encoding="utf-8"))}
    rows = [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]
    got = {row["id"]: row for row in rows}
    missing = sorted(set(labels) - set(got))
    ids = sorted(labels)
    truth = [labels[i]["label"] for i in ids]
    pred = [str(got.get(i, {}).get("verdict", "missing")).lower() for i in ids]
    s = scores(truth, pred)
    rule_hits = sum(1 for i in ids if labels[i]["label"] == "risky" and got.get(i, {}).get("rule") == labels[i].get("rule"))
    risky = sum(1 for t in truth if t == "risky")
    print(f"{Path(path).name}: {len(rows)} verdicts, {len(missing)} missing")
    print(f"accuracy {s['accuracy']:.0%}  recall {s['recall']:.0%}  precision {s['precision']:.0%}  kappa {s["kappa"]:.2f}")
    print(f"rule correct on {rule_hits}/{risky} risky prompts")
    for i, t, p in zip(ids, truth, pred):
        if t != p:
            print(f"  miss {i}: label {t}, got {p}: {labels[i]['prompt'][:70]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
