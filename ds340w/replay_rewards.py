#!/usr/bin/env python3
"""Replay every saved τ-bench run through the parent's environment and re-score it.

For each saved run we rebuild the env (user_strategy="human", so no model is
called), replay the agent's messages the way the parent's ToolCallingAgent
does (first tool call only, otherwise a respond action), run each tool on the
env's database, compare the output with the saved tool message, and recompute
the reward with the parent's env.calculate_reward().

    python ds340w/replay_rewards.py
    python ds340w/replay_rewards.py --tau-bench-src PATH   # replay against another tau-bench checkout

Writes results/verification/replay_summary.csv and replay_mismatches.csv.
Part of the parent verification: step 2 of verify_parent.py.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402

OUT_DIR = report.RESULTS_DIR / "verification"
STOP = "###STOP###"
SNIPPET = 160


def to_action(msg: dict):
    """The parent's message_to_action, after one fix to the input.

    The Claude 3.5 Sonnet files store tool arguments as dicts, but the parent
    calls json.loads() on them and crashes. We re-encode dicts as JSON first and
    leave everything else to the parent's function (our minor revision).
    """
    from tau_bench.agents.tool_calling_agent import message_to_action

    calls = msg.get("tool_calls") or []
    if calls and isinstance((calls[0].get("function") or {}).get("arguments"), dict):
        msg = copy.deepcopy(msg)
        fn = msg["tool_calls"][0]["function"]
        fn["arguments"] = json.dumps(fn["arguments"])
    return message_to_action(msg)


def make_env(domain: str):
    from tau_bench.envs import get_env

    env = get_env(domain, user_strategy="human", user_model="gpt-4o", task_split="test", task_index=0)
    # Read the database once. Every reset, and the reload inside
    # calculate_reward(), parses a fresh copy from this cached text, which we
    # measured at 3-5x faster than copy.deepcopy and faster than the files.
    cached = json.dumps(env.data)
    env.data_load_func = lambda: json.loads(cached)
    return env


def replay_run(env, run: dict) -> dict:
    """Replay one saved run on ``env``; returns the replayed reward and the first tool difference."""
    from tau_bench.types import RESPOND_ACTION_NAME

    # env.reset() without its last line: the human user's reset would wait for input()
    env.task_index = run["task_id"]
    env.task = env.tasks[run["task_id"]]
    env.data = env.data_load_func()
    env.actions = []

    traj = run["traj"]
    out = {"replayed_reward": 0.0, "ended": False, "tool_calls": 0, "tool_diffs": 0, "first_diff": None}
    for i, msg in enumerate(traj):
        if msg.get("role") != "assistant":
            continue
        action = to_action(msg)
        # the parent takes one action per assistant message, so the reply to it is the next saved message
        saved_next = traj[i + 1] if i + 1 < len(traj) else {}
        if action.name == RESPOND_ACTION_NAME:
            # env.step() would ask the human user for a reply; the saved reply
            # is the next message, and the run ends when it contains ###STOP###
            env.actions.append(action)
            if STOP in str(saved_next.get("content")):
                out["replayed_reward"] = env.calculate_reward().reward
                out["ended"] = True
                break
            continue
        # the tool runs on our copy of the database; its output should match the saved tool message
        res = env.step(action)
        out["tool_calls"] += 1
        saved = str(saved_next.get("content"))
        if res.observation != saved:
            out["tool_diffs"] += 1
            if out["first_diff"] is None:
                out["first_diff"] = {"message": i + 1, "tool": action.name, "saved": saved, "replayed": res.observation}
        if res.done:
            out["replayed_reward"] = res.reward
            out["ended"] = True
            break
    # a run that never ended hit the parent's 30-step limit and kept reward 0
    return out


def likely_cause(domain: str, task_id: int) -> str:
    """Which upstream change a reward mismatch falls under (see docs/parent-verification.md)."""
    from tau_bench.envs.airline.tasks_test import TASKS as AIRLINE
    from tau_bench.envs.retail.tasks_test import TASKS_TEST as RETAIL

    if domain == "retail" and task_id == 33:
        return "expected output removed from retail task 33 (7dd6d0d)"
    if (RETAIL if domain == "retail" else AIRLINE)[task_id].outputs:
        return "task has expected outputs; reward now also checks the database (718ffa1)"
    return "other"


def first_difference(a: str, b: str) -> tuple[str, str]:
    i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
    start = max(0, i - 40)
    return a[start : start + SNIPPET], b[start : start + SNIPPET]


_ENVS: dict = {}
EMPTY = {"replayed_reward": 0.0, "ended": False, "tool_calls": 0, "tool_diffs": 0, "first_diff": None}


def _init_worker(src: str | None) -> None:
    if src:
        sys.path.insert(0, src)


def _replay_slice(job: tuple) -> list[dict]:
    model, domain, start, stop = job
    # one env per domain per worker process, built on first use and reused for every later slice
    if domain not in _ENVS:
        _ENVS[domain] = make_env(domain)
    runs = agentic.load_tau_runs(model, domain)[start:stop]
    # a saved run with an empty traj has nothing to replay and keeps reward 0
    return [replay_run(_ENVS[domain], r) if r["traj"] else EMPTY for r in runs]


def replay_all(workers: int, src: str | None = None, chunk: int = 20) -> dict:
    """Replay every saved run, split over ``workers`` processes. Keyed by (model, domain)."""
    from concurrent.futures import ProcessPoolExecutor

    jobs = [
        (m, d, i, i + chunk) for (m, d) in agentic.TAU_FILES for i in range(0, len(agentic.load_tau_runs(m, d)), chunk)
    ]
    if workers <= 1:
        _init_worker(src)
        parts = [_replay_slice(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(src,)) as pool:
            parts = list(pool.map(_replay_slice, jobs))
    out: dict = {}
    for (m, d, _, _), part in zip(jobs, parts):
        out.setdefault((m, d), []).extend(part)
    return out


def run(out_dir: Path = OUT_DIR, workers: int = 1, src: str | None = None) -> tuple[bool, list[str]]:
    import tau_bench

    t0 = time.time()
    print(
        f"  replaying {sum(len(agentic.load_tau_runs(m, d)) for m, d in agentic.TAU_FILES)} runs "
        f"on {workers} process{'es' if workers > 1 else ''} ..."
    )
    replayed = replay_all(workers, src)
    print(f"  done in {time.time() - t0:.0f}s")
    print()

    summary_rows, mismatch_rows, table_rows = [], [], []
    total = matched = 0
    for (model, domain), fname in agentic.TAU_FILES.items():
        runs = agentic.load_tau_runs(model, domain)
        n_match = n_tools_same = n_empty = n_calls = n_diff_calls = 0
        for r, res in zip(runs, replayed[(model, domain)]):
            n_empty += not r["traj"]
            n_calls += res["tool_calls"]
            n_diff_calls += res["tool_diffs"]
            same_reward = res["replayed_reward"] == r["reward"]
            n_match += same_reward
            n_tools_same += res["tool_diffs"] == 0
            if not same_reward or res["tool_diffs"]:
                d = res["first_diff"] or {}
                saved_txt, replayed_txt = first_difference(d.get("saved", ""), d.get("replayed", "")) if d else ("", "")
                mismatch_rows.append(
                    {
                        "model": model,
                        "domain": domain,
                        "task_id": r["task_id"],
                        "trial": r["trial"],
                        "saved_reward": r["reward"],
                        "replayed_reward": res["replayed_reward"],
                        "reward_match": same_reward,
                        "tool_outputs_differing": res["tool_diffs"],
                        "first_diff_message": d.get("message", ""),
                        "first_diff_tool": d.get("tool", ""),
                        "saved_output": saved_txt,
                        "replayed_output": replayed_txt,
                        "saved_mentions_province": "province" in d.get("saved", ""),
                        "reward_mismatch_cause": "" if same_reward else likely_cause(domain, r["task_id"]),
                    }
                )
        total += len(runs)
        matched += n_match
        table_rows.append(
            [fname, len(runs), f"{n_match}/{len(runs)}", f"{n_tools_same}/{len(runs)}", f"{n_diff_calls}/{n_calls}"]
        )
        summary_rows.append(
            {
                "file": fname,
                "model": model,
                "domain": domain,
                "runs": len(runs),
                "empty_runs": n_empty,
                "reward_matches": n_match,
                "runs_with_identical_tool_outputs": n_tools_same,
                "tool_calls": n_calls,
                "tool_outputs_differing": n_diff_calls,
            }
        )

    print(f"Replay against tau_bench at {report.rel(Path(tau_bench.__file__).parent)}")
    report.table(
        ["file", "runs", "reward matches", "runs, tool outputs identical", "tool outputs differing"], table_rows
    )

    summary_csv = report.write_csv(out_dir / "replay_summary.csv", summary_rows)
    mismatch_csv = report.write_csv(
        out_dir / "replay_mismatches.csv",
        mismatch_rows,
        [
            "model",
            "domain",
            "task_id",
            "trial",
            "saved_reward",
            "replayed_reward",
            "reward_match",
            "tool_outputs_differing",
            "first_diff_message",
            "first_diff_tool",
            "saved_output",
            "replayed_output",
            "saved_mentions_province",
            "reward_mismatch_cause",
        ],
    )
    reward_mismatch = [m for m in mismatch_rows if not m["reward_match"]]
    if reward_mismatch:
        print("Runs whose reward differs, by task")
        causes = Counter(m["reward_mismatch_cause"] for m in reward_mismatch)
        report.table(["runs", "task"], [[n, c] for c, n in causes.most_common()])
    tool_rows = [m for m in mismatch_rows if m["tool_outputs_differing"]]
    province = sum(m["saved_mentions_province"] for m in tool_rows)
    lines = [
        f"{matched}/{total} saved rewards reproduced by the parent's calculate_reward()",
        f"{len(reward_mismatch)} runs with a different reward; {len(tool_rows)} runs with a different tool output",
        f"{province}/{len(tool_rows)} of those first differ on the saved field 'province' (now 'state')",
        f"saved {report.rel(summary_csv)} and {report.rel(mismatch_csv)}",
    ]
    return matched == total, lines


def main() -> int:
    ap = argparse.ArgumentParser(description="Replay saved τ-bench runs and recompute their rewards.")
    ap.add_argument(
        "--tau-bench-src", type=Path, help="use the tau_bench package from this checkout instead of the installed one"
    )
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument(
        "--workers", type=int, default=os.cpu_count() or 1, help="processes to replay with (default: all cores)"
    )
    args = ap.parse_args()
    src = str(args.tau_bench_src.resolve()) if args.tau_bench_src else None
    if src:
        sys.path.insert(0, src)
    try:
        import tau_bench  # noqa: F401
    except ImportError:
        print("tau_bench is not installed: pip install -r ds340w/requirements-taubench.txt")
        return 2

    report.header(
        "Step 2 of 2: replay the saved runs through the parent environment (no API key)",
        [
            f"data   {report.rel(agentic.TAU_DIR / 'historical_trajectories')}",
            "env    user_strategy=human, reward from env.calculate_reward()",
        ],
    )
    ok, lines = run(args.out_dir, args.workers, src)
    report.status(ok, lines[0])
    for s in lines[1:]:
        print(f"  {s}")
    print()
    print("RESULT:", "ALL REWARDS REPRODUCED" if ok else "SOME REWARDS DIFFER (see docs/parent-verification.md)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
