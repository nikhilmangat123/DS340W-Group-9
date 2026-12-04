"""Metrics: τ-bench's pass^k and our judge metrics."""
from __future__ import annotations

from math import comb


def is_success(reward: float) -> bool:
    # same tolerance as tau_bench/run.py display_metrics
    return (1 - 1e-6) <= reward <= (1 + 1e-6)


def pass_hat_k(runs: list[dict], ks: list[int] | None = None) -> dict[int, float]:
    """pass^k as in tau_bench/run.py display_metrics.

    For each task with c successes out of n trials the chance that k trials
    drawn without replacement all succeed is C(c,k)/C(n,k); pass^k is the mean
    over tasks. n is the number of distinct trial ids, as in the parent.
    """
    n = len({r["trial"] for r in runs})
    c: dict[int, int] = {}
    for r in runs:
        c[r["task_id"]] = c.get(r["task_id"], 0) + is_success(r["reward"])
    ks = ks or list(range(1, n + 1))
    return {k: sum(comb(x, k) / comb(n, k) for x in c.values()) / len(c) for k in ks}
