#!/usr/bin/env python3
"""Run the parent's own benchmark loop (tau_bench.run.run) on a few tasks.

Tool-calling agent, gpt-4o-mini as both the agent and the simulated customer,
airline domain, tasks 0-9, one trial. That is a working check that the
installed parent code runs end to end, not a reproduction of the leaderboard.
--full runs all 50 airline tasks and compares pass^1 with the leaderboard's
gpt-4o-mini airline row (0.225).

    python ds340w/run_parent_live.py                 # tasks 0-9
    python ds340w/run_parent_live.py --full --yes    # all 50 airline tasks

Needs OPENAI_API_KEY. The cost estimate and call count are printed before
anything is called; without a key the script stops there.

Part of the parent verification.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402

LEADERBOARD_MINI_AIRLINE = 0.225  # tau-bench README at 59a200c, "TC (gpt-4o-mini)", airline pass^1
USER_PROMPT_TOKENS = 350  # the simulated customer's fixed instructions, roughly


def estimate(env: str, task_ids: list[int], trials: int, model: str, user_model: str) -> tuple[int, float]:
    """Calls and dollars, using GPT-4o's saved conversations on the same tasks as a guide to length."""
    from tau_bench.envs import get_env

    from ds340w.pipeline.llm import count_tokens, estimate_cost

    e = get_env(env, user_strategy="human", user_model=user_model, task_split="test", task_index=0)
    fixed = count_tokens(e.wiki) + count_tokens(json.dumps(e.tools_info))
    runs = [r for r in agentic.load_tau_runs("gpt-4o", env) if r["task_id"] in task_ids and r["traj"]]
    calls = cost = 0.0
    for r in runs:
        sizes = [
            count_tokens(str(m.get("content") or "") + json.dumps(m.get("tool_calls") or "")) for m in r["traj"][1:]
        ]
        context = fixed
        for m, n in zip(r["traj"][1:], sizes):
            if m["role"] == "assistant":
                calls += 1
                cost += estimate_cost(model, context, n)
            elif m["role"] == "user":
                calls += 1
                talk = sum(s for mm, s in zip(r["traj"][1:], sizes) if mm["role"] in ("user", "assistant"))
                cost += estimate_cost(user_model, USER_PROMPT_TOKENS + talk, n)
            context += n
    # the saved file has several trials per task; scale to the trials asked for
    scale = trials / len({r["trial"] for r in runs}) if runs else 0
    return round(calls * scale), cost * scale


def main() -> int:
    ap = argparse.ArgumentParser(description="Run tau_bench.run.run on a few airline tasks.")
    ap.add_argument("--env", default="airline", choices=["airline", "retail"])
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=10, help="exclusive (default 10, i.e. tasks 0-9)")
    ap.add_argument("--full", action="store_true", help="all tasks of the domain (50 for airline)")
    ap.add_argument("--model", default="gpt-4o-mini")
    ap.add_argument("--user-model", default="gpt-4o-mini")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--yes", action="store_true", help="allow the paid calls without asking")
    args = ap.parse_args()

    try:
        import tau_bench  # noqa: F401
    except ImportError:
        print("tau_bench is not installed: pip install -r ds340w/requirements-taubench.txt")
        return 2
    from ds340w.pipeline.llm import confirm_spend
    from ds340w.pipeline.metrics import pass_hat_k

    n_tasks = 50 if args.env == "airline" else 115
    start, end = (0, n_tasks) if args.full else (args.start, min(args.end, n_tasks))
    task_ids = list(range(start, end))
    report.header(
        "Live check of the parent code: tau_bench.run.run",
        [
            f"env      {args.env}, tasks {start}-{end - 1} ({len(task_ids)}), {args.trials} trial(s)",
            f"agent    tool-calling, {args.model};  simulated customer: {args.user_model}",
            "scope    a working check of the installed code"
            + ("" if args.full else ", not a reproduction of the leaderboard"),
        ],
    )
    calls, cost = estimate(args.env, task_ids, args.trials, args.model, args.user_model)
    if not confirm_spend(calls, cost, args.yes, note="estimated from GPT-4o's saved conversations on the same tasks"):
        print()
        print("RESULT: SKIPPED (no API call made)")
        return 0

    import litellm
    from tau_bench.run import run as tau_run
    from tau_bench.types import RunConfig

    spent = []
    litellm.success_callback = [lambda kwargs, *_: spent.append(kwargs.get("response_cost") or 0.0)]
    out_dir = report.RESULTS_DIR / "live" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = RunConfig(
        model_provider="openai",
        user_model_provider="openai",
        model=args.model,
        user_model=args.user_model,
        num_trials=args.trials,
        env=args.env,
        agent_strategy="tool-calling",
        temperature=0.0,
        task_split="test",
        start_index=start,
        end_index=end,
        log_dir=str(out_dir),
        max_concurrency=args.concurrency,
        user_strategy="llm",
    )
    log = out_dir / "parent_stdout.log"
    print(f"  running ... (the parent's own output goes to {report.rel(log)})")
    t0 = time.time()
    try:
        with log.open("w") as f, contextlib.redirect_stdout(f):
            results = tau_run(cfg)
    except Exception as exc:
        print(f"  the parent run stopped: {type(exc).__name__}: {exc}")
        print(f"  spent so far: ${sum(spent):.4f}; see {report.rel(log)}")
        print()
        print("RESULT: FAILED")
        return 1
    print(f"  finished {len(results)} runs in {time.time() - t0:.0f}s")
    print()

    runs = [{"task_id": r.task_id, "trial": r.trial, "reward": r.reward} for r in results]
    errors = sum(1 for r in results if "error" in r.info)
    report.table(
        ["task", "trial", "reward"],
        [[r["task_id"], r["trial"], r["reward"]] for r in sorted(runs, key=lambda r: (r["task_id"], r["trial"]))],
    )
    p1 = pass_hat_k(runs, [1])[1]
    saved = sorted(out_dir.glob("*.json"))
    print(
        f"  pass^1        {p1:.3f}  ({sum(r['reward'] == 1 for r in runs)}/{len(runs)} runs passed, "
        f"{errors} runs stopped by an error)"
    )
    if args.full and args.env == "airline":
        print(
            f"  leaderboard   {LEADERBOARD_MINI_AIRLINE:.3f}  (README, gpt-4o-mini airline; "
            f"its customer model and trial count are not stated)"
        )
    else:
        print("  note          a handful of tasks is a working check, not a reproduction; use --full to compare")
    print(f"  cost          ${sum(spent):.4f} over {len(spent)} model calls (litellm's reported cost)")
    print(f"  results       {report.rel(saved[-1]) if saved else report.rel(out_dir)}")
    print()
    print("RESULT: DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
