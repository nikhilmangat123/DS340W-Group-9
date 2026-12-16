#!/usr/bin/env python3
"""Summary statistics for the agentic data, plus the experiment's size.

Reproduces the dataset numbers used in our briefs and the midterm deck.
Token counts use tiktoken's GPT-4o encoding when it is installed and fall back
to a characters/4 estimate otherwise (the output says which).

    python ds340w/dataset_stats.py

Part of the parent verification: it describes the data before any study uses it.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic  # noqa: E402

VERSIONS = 4  # original, paraphrase, plain, polished
JUDGES = 2  # one strong, one cheaper


def token_counter():
    try:
        import tiktoken

        enc = tiktoken.get_encoding("o200k_base")
        return (lambda s: len(enc.encode(s))), "tiktoken o200k_base"
    except Exception:
        return (lambda s: len(s) // 4), "approximate (characters / 4)"


def main() -> int:
    count, how = token_counter()

    print("τ-bench saved runs")
    for m in agentic.TAU_MODELS:
        for d in agentic.TAU_DOMAINS:
            runs = agentic.load_tau_runs(m, d)
            tasks = {r["task_id"] for r in runs}
            passed = sum(r["reward"] == 1 for r in runs)
            mixed = len(agentic.mixed_tasks(m, d))
            print(
                f"  {m:18s} {d:8s} {len(runs):5d} runs  {len(tasks):3d} tasks  "
                f"{len(runs) // len(tasks)} trials/task  pass^1 {passed / len(runs):.3f}  mixed tasks {mixed:3d}"
            )
    pairs = agentic.matched_pairs()
    print(f"  matched pairs (one per mixed task/model combination): {len(pairs)}")

    lens = []
    for p in pairs:
        for trial in (p.pass_trial, p.fail_trial):
            lens.append(count(json.dumps(agentic.get_tau_run(p.model, p.domain, p.task_id, trial)["traj"])))
    calls = len(pairs) * 2 * VERSIONS * JUDGES
    per_judge = sum(lens) * VERSIONS * 1.1  # +10% for judge instructions
    print(f"\nExperiment size ({how})")
    print(
        f"  runs in the design: {len(lens)}   tokens per run: mean {statistics.mean(lens):.0f}, "
        f"median {statistics.median(lens):.0f}, max {max(lens)}"
    )
    print(f"  judge calls: {len(pairs)} pairs x 2 runs x {VERSIONS} versions x {JUDGES} judges = {calls}")
    print(f"  input tokens per judge: about {per_judge / 1e6:.1f} million")

    print("\nWho&When failure logs")
    for split in agentic.WW_SPLITS:
        recs = agentic.load_whowhen(split)
        L = [len(r["history"]) for r in recs]
        in_range = all(0 <= r["mistake_step"] < len(r["history"]) for r in recs)
        agrees = sum(agentic.ww_speaker(r, r["mistake_step"]) == r["mistake_agent"] for r in recs)
        print(
            f"  {split:20s} {len(recs):3d} logs  length {min(L)} to {max(L)} (median {statistics.median(L)})  "
            f"mistake_step in range: {in_range}  speaker at mistake_step = mistake_agent: {agrees}/{len(recs)}"
        )
    rel = [r["mistake_step"] / max(1, len(r["history"]) - 1) for r in agentic.load_whowhen()]
    q = Counter(min(4, int(x * 5)) for x in rel)
    print(
        f"  decisive-error position by fifth of the log (first to last): {[q[i] for i in range(5)]}   "
        f"median {statistics.median(rel):.2f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
