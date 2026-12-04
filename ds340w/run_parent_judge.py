#!/usr/bin/env python3
"""Run the parent's LLM judge on failed saved runs.

tau-bench's auto_error_identification.py is told that a run failed and asks a
model who is at fault (user, agent or environment) and, for agent faults,
what kind of fault it is. This runs its fault_assignment_analysis and
fault_type_analysis functions unchanged on the first N failed runs of one
saved file (the parent's own selection rule), through our cached LLM client.

    python ds340w/run_parent_judge.py                    # 10 failed GPT-4o retail runs
    python ds340w/run_parent_judge.py -n 20 --domain airline --yes

Needs OPENAI_API_KEY. Without it, prints the estimate and exits without
calling anything. Reruns are answered from results/cache/llm/ for free.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report  # noqa: E402

OUTPUT_TOKENS = {"classify": 30, "generate": 200}   # rough sizes of the judge's answers


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the parent's fault judge on failed saved τ-bench runs.")
    ap.add_argument("-n", type=int, default=10, help="number of failed runs (default 10)")
    ap.add_argument("--agent-model", default="gpt-4o", choices=["gpt-4o", "claude-3.5-sonnet"])
    ap.add_argument("--domain", default="retail", choices=["retail", "airline"])
    ap.add_argument("--judge-model", default=None,
                    help="judge model (default gpt-4.1-nano, the cheapest OpenAI model that accepts the "
                         "parent's temperature and JSON settings in litellm's price table)")
    ap.add_argument("--yes", action="store_true", help="allow the paid calls without asking")
    args = ap.parse_args()

    try:
        import tau_bench  # noqa: F401
    except ImportError:
        print("tau_bench is not installed: pip install -r ds340w/requirements-taubench.txt")
        return 2
    from ds340w.pipeline.judges import DEFAULT_JUDGE_MODEL, FaultAssignment
    from ds340w.pipeline.llm import LLMClient, confirm_spend, estimate_cost
    from ds340w.pipeline.sources import SavedRuns

    model = args.judge_model or DEFAULT_JUDGE_MODEL
    items = SavedRuns(args.agent_model, args.domain, outcome="fail", limit=args.n).items()
    report.header("Parent LLM judge: who is at fault in a failed run? (auto_error_identification.py)", [
        f"runs        first {len(items)} failed {args.agent_model} {args.domain} runs in the saved file",
        f"judge       {model}, through the parent's API with our on-disk cache",
        "note        the judge is told each run failed; it explains failures, it does not detect them",
    ])

    judge = FaultAssignment(model=model, client=LLMClient())
    tokens = sum(judge.prompt_tokens(i) for i in items)
    # two calls (classify, generate) for fault assignment, two more for agent faults
    calls = 4 * len(items)
    cost = estimate_cost(model, 2 * tokens, len(items) * 2 * (OUTPUT_TOKENS["classify"] + OUTPUT_TOKENS["generate"]))
    if not confirm_spend(calls, cost, args.yes):
        print()
        print("RESULT: SKIPPED (no API call made)")
        return 0

    rows = []
    for it in items:
        v = judge.judge(it)
        rows.append({"task_id": it.task_id, "trial": it.trial, **v})
        print(f"  task {it.task_id:>3d} trial {it.trial}: {v['fault_author']:<11s} {v['fault_type']}")
    print()

    n = len(rows)
    authors = Counter(r["fault_author"] for r in rows)
    agent = [r for r in rows if r["fault_author"] == "agent"]
    types = Counter(r["fault_type"] for r in agent)
    print(f"Fault author ({n} failed runs)")
    report.table(["author", "runs", "share"],
                 [[a, authors[a], f"{authors[a] / n:.0%}"] for a in ("user", "agent", "environment")])
    print(f"Fault type ({len(agent)} runs blamed on the agent)")
    report.table(["fault type", "runs", "share"],
                 [[t, types[t], f"{types[t] / len(agent):.0%}" if agent else "-"]
                  for t in ("called_wrong_tool", "used_wrong_tool_argument", "goal_partially_completed", "other")])

    out_dir = report.RESULTS_DIR / "parent_judge"
    stem = f"{args.agent_model}-{args.domain}-n{n}-{model}"
    report.write_csv(out_dir / f"{stem}.csv", rows)
    (out_dir / f"{stem}.json").write_text(json.dumps({
        "fault_assignment_analysis": [{"task_id": r["task_id"], "author": r["fault_author"],
                                       "description": r["fault_description"]} for r in rows],
        "fault_type_analysis": [{"task_id": r["task_id"], "fault_type": r["fault_type"],
                                 "description": r["fault_type_description"]} for r in agent],
    }, indent=2))
    print(f"  {judge.client.stats()}")
    print(f"  saved {report.rel(out_dir / stem)}.csv and .json")
    print()
    print("RESULT: DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
