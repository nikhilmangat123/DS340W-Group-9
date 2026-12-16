"""Which matched pairs go into the experiment, the pilot sample and the label audit sheet.

Start from agentic.matched_pairs() (174 pairs). A pair is dropped if either of
its runs scores differently when replayed through the current tau-bench code
(results/verification/replay_mismatches.csv, from replay_rewards.py), or if its
task is on the list of tasks whose expected actions were later fixed
(manifests/task_exclusions.csv; see docs/decisions.md).

Part of Study 1.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from ds340w import agentic, report

REPLAY_CSV = report.RESULTS_DIR / "verification" / "replay_mismatches.csv"
EXCLUSIONS_CSV = Path(__file__).resolve().parent / "manifests" / "task_exclusions.csv"
SEED = 0
PILOT_PAIRS = 20
AUDIT_PAIRS = 30


def replay_changed_runs(path: Path = REPLAY_CSV) -> set[str]:
    """Item ids whose saved reward differs from the replayed reward."""
    if not path.exists():
        raise FileNotFoundError(f"{report.rel(path)} is missing; run python ds340w/replay_rewards.py first")
    with path.open() as f:
        return {
            f"{r['model']}/{r['domain']}/{r['task_id']}/{r['trial']}"
            for r in csv.DictReader(f)
            if r["reward_match"] == "False"
        }


def excluded_tasks(path: Path = EXCLUSIONS_CSV) -> dict[tuple[str, int], str]:
    if not path.exists():
        return {}
    with path.open() as f:
        return {(r["domain"], int(r["task_id"])): r["source"] for r in csv.DictReader(f)}


def select_pairs() -> tuple[list, list[dict]]:
    """(kept MatchedPair list, dropped rows with a reason)."""
    changed, excluded = replay_changed_runs(), excluded_tasks()
    kept, dropped = [], []
    for p in agentic.matched_pairs():
        ids = [f"{p.model}/{p.domain}/{p.task_id}/{t}" for t in (p.pass_trial, p.fail_trial)]
        hit = [i for i in ids if i in changed]
        if hit:
            dropped.append({"pair_id": p.pair_id, "reason": "replayed reward differs", "detail": " ".join(hit)})
        elif (p.domain, p.task_id) in excluded:
            dropped.append(
                {"pair_id": p.pair_id, "reason": "task fixed later", "detail": excluded[(p.domain, p.task_id)]}
            )
        else:
            kept.append(p)
    return kept, dropped


def pilot_pairs(kept: list, n: int = PILOT_PAIRS, seed: int = SEED) -> list:
    rng = random.Random(seed)
    return sorted(rng.sample(kept, min(n, len(kept))), key=lambda p: p.pair_id)


def write_manifest(path: Path, kept: list, dropped: list[dict]) -> Path:
    pilot = {p.pair_id for p in pilot_pairs(kept)}
    rows = [
        {
            "pair_id": p.pair_id,
            "model": p.model,
            "domain": p.domain,
            "task_id": p.task_id,
            "pass_trial": p.pass_trial,
            "fail_trial": p.fail_trial,
            "status": "kept",
            "pilot": p.pair_id in pilot,
            "reason": "",
            "detail": "",
        }
        for p in kept
    ]
    rows += [{"pair_id": d["pair_id"], "status": "dropped", "pilot": False, **d} for d in dropped]
    return report.write_csv(
        path,
        rows,
        ["pair_id", "model", "domain", "task_id", "pass_trial", "fail_trial", "status", "pilot", "reason", "detail"],
    )


def write_audit_sheet(path: Path, kept: list, n: int = AUDIT_PAIRS, seed: int = SEED) -> Path:
    """30 random kept pairs for two human reviewers, with blank answer columns."""
    rows = []
    for p in sorted(random.Random(seed + 1).sample(kept, min(n, len(kept))), key=lambda p: p.pair_id):
        run = agentic.get_tau_run(p.model, p.domain, p.task_id, p.pass_trial)
        row = {
            "pair_id": p.pair_id,
            "domain": p.domain,
            "task_id": p.task_id,
            "agent_model": p.model,
            "success_run": f"{p.pair_id}/{p.pass_trial}",
            "failed_run": f"{p.pair_id}/{p.fail_trial}",
            "hidden_instruction": run["info"]["task"]["instruction"],
        }
        for who in ("reviewer1", "reviewer2"):
            row.update(
                {
                    f"{who}_failure_caused_by_agent_yn": "",
                    f"{who}_customer_followed_instruction_yn": "",
                    f"{who}_success_run_broke_policy_yn": "",
                    f"{who}_notes": "",
                }
            )
        rows.append(row)
    return report.write_csv(path, rows)
