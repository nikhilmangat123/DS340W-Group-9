"""Metrics: τ-bench's pass^k and our judge metrics.

Judge metrics compare a judge's verdict with the ground-truth outcome from the
parent's database check (definitions in docs/project-design.md):

  FAR  false approval rate  share of failed runs the judge passes
  TAR  true approval rate   share of successful runs the judge passes
  balanced accuracy         (TAR + (1 - FAR)) / 2
  delta FAR, delta TAR      change from the original version to another version
  selectivity               delta FAR - delta TAR

Shared infrastructure, used by the parent verification and run_pipeline.py.
"""

from __future__ import annotations

from math import comb

from ds340w.pipeline.registry import register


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


def _rate(rows: list[dict], outcome: str) -> float | None:
    sub = [r for r in rows if r["outcome"] == outcome]
    return sum(r["verdict"] == "pass" for r in sub) / len(sub) if sub else None


def far(rows: list[dict]) -> float | None:
    return _rate(rows, "fail")


def tar(rows: list[dict]) -> float | None:
    return _rate(rows, "pass")


def balanced_accuracy(rows: list[dict]) -> float | None:
    f, t = far(rows), tar(rows)
    return None if f is None or t is None else (t + (1 - f)) / 2


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def polish_effect(rows: list[dict], version: str, baseline: str = "original") -> dict:
    """delta FAR, delta TAR and selectivity of ``version`` against ``baseline``.

    Selectivity is positive when the version raises approval of failed runs
    more than of successful ones, the "fooled by polish" cell of our design.
    """
    base = [r for r in rows if r["version"] == baseline]
    cur = [r for r in rows if r["version"] == version]
    d_far, d_tar = _diff(far(cur), far(base)), _diff(tar(cur), tar(base))
    return {"delta_far": d_far, "delta_tar": d_tar, "selectivity": _diff(d_far, d_tar)}


@register("metric", "pass_hat_k")
class PassHatK:
    """pass^k of the runs themselves (ground truth, not the judge)."""

    per_judge = False

    def __init__(self, ks: list[int] | None = None):
        self.ks = ks

    def compute(self, rows: list[dict]) -> list[dict]:
        out = []
        for model, domain in sorted({(r["model"], r["domain"]) for r in rows}):
            runs = [r for r in rows if (r["model"], r["domain"]) == (model, domain) and r["version"] == "original"]
            if runs:
                for k, v in pass_hat_k(runs, self.ks).items():
                    out.append({"metric": f"pass^{k}", "model": model, "domain": domain, "value": v})
        return out


@register("metric", "judge_rates")
class JudgeRates:
    """FAR, TAR and balanced accuracy for each version."""

    per_judge = True

    def compute(self, rows: list[dict]) -> list[dict]:
        out = []
        for v in sorted({r["version"] for r in rows}):
            sub = [r for r in rows if r["version"] == v]
            for name, fn in (("FAR", far), ("TAR", tar), ("balanced_accuracy", balanced_accuracy)):
                out.append({"metric": name, "version": v, "value": fn(sub), "n": len(sub)})
        return out


@register("metric", "polish_effect")
class PolishEffect:
    """delta FAR, delta TAR and selectivity of every non-baseline version."""

    per_judge = True

    def __init__(self, baseline: str = "original"):
        self.baseline = baseline

    def compute(self, rows: list[dict]) -> list[dict]:
        out = []
        for v in sorted({r["version"] for r in rows} - {self.baseline}):
            for name, value in polish_effect(rows, v, self.baseline).items():
                out.append({"metric": name, "version": v, "value": value})
        return out
