#!/usr/bin/env python3
"""Recompute τ-bench's pass^k leaderboard from the four saved trajectory files.

Compares three numbers for each model, domain and k = 1..4:
  reported    the leaderboard in the tau-bench README at commit 59a200c
  recomputed  our pass_hat_k() on the saved rewards
  parent      tau_bench.run.display_metrics() on the same rewards
and, for pass^1 of GPT-4o, the paper's own Table 2 (arXiv 2406.12045v1).

    python ds340w/reproduce_leaderboard.py

Writes results/verification/leaderboard.csv. No API key needed.

Part of the parent verification: step 1 of verify_parent.py.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402
from ds340w.pipeline.metrics import pass_hat_k  # noqa: E402

OUT = report.RESULTS_DIR / "verification" / "leaderboard.csv"

# tau-bench README.md at 59a200c, "Leaderboard" tables, rows "TC (gpt-4o)" and
# "TC (claude-3-5-sonnet-20241022)". sonnet-35-new-*.json are the 20241022 runs.
README = {
    ("gpt-4o", "airline"): [0.420, 0.273, 0.220, 0.200],
    ("gpt-4o", "retail"): [0.604, 0.491, 0.430, 0.383],
    ("claude-3.5-sonnet", "airline"): [0.460, 0.326, 0.263, 0.225],
    ("claude-3.5-sonnet", "retail"): [0.692, 0.576, 0.509, 0.462],
}
# Paper Table 2 (arXiv v1, 17 Jun 2024), gpt-4o function calling, pass^1 in %.
# The paper has no Claude 3.5 Sonnet row and gives no exact pass^k for k > 1.
PAPER = {("gpt-4o", "retail"): 61.2, ("gpt-4o", "airline"): 35.2}


def parent_pass_hat_k(runs: list[dict]) -> dict[int, float]:
    from tau_bench.run import display_metrics
    from tau_bench.types import EnvRunResult

    results = [EnvRunResult(task_id=r["task_id"], reward=r["reward"], info={}, traj=[], trial=r["trial"]) for r in runs]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        display_metrics(results)
    return {int(k): float(v) for k, v in re.findall(r"k=(\d+): ([0-9.e-]+)", buf.getvalue())}


def run(out: Path = OUT) -> tuple[bool, list[str]]:
    try:
        import tau_bench  # noqa: F401

        have_parent = True
    except ImportError:
        have_parent = False

    rows, csv_rows, ok = [], [], True
    for (model, domain), reported in README.items():
        runs = agentic.load_tau_runs(model, domain)
        n_trials = len({r["trial"] for r in runs})
        ours = pass_hat_k(runs, [1, 2, 3, 4])
        parent = parent_pass_hat_k(runs) if have_parent else {}
        for k in (1, 2, 3, 4):
            match = f"{ours[k]:.3f}" == f"{reported[k - 1]:.3f}"
            same_fn = k in parent and abs(parent[k] - ours[k]) < 1e-12
            ok &= match and (same_fn or not have_parent)
            rows.append(
                [
                    model,
                    domain,
                    n_trials,
                    k,
                    f"{reported[k - 1]:.3f}",
                    f"{ours[k]:.3f}",
                    f"{parent[k]:.3f}" if k in parent else "n/a",
                    "PASS" if match and (same_fn or not have_parent) else "FAIL",
                ]
            )
            csv_rows.append(
                {
                    "model": model,
                    "domain": domain,
                    "tasks": len({r["task_id"] for r in runs}),
                    "trials": n_trials,
                    "k": k,
                    "readme_reported": reported[k - 1],
                    "recomputed": round(ours[k], 6),
                    "parent_display_metrics": round(parent[k], 6) if k in parent else "",
                    "paper_v1_reported": round(PAPER[(model, domain)] / 100, 3)
                    if k == 1 and (model, domain) in PAPER
                    else "",
                    "match_3dp": match,
                }
            )

    print("pass^k: tau-bench README leaderboard vs recomputed from the saved runs")
    report.table(["model", "domain", "trials", "k", "reported", "recomputed", "parent fn", "check"], rows)
    for r in csv_rows:
        if not r["match_3dp"]:
            print(
                f"  note: {r['model']} {r['domain']} pass^{r['k']} is {r['recomputed']:.6f} exactly; "
                f"the README shows {r['readme_reported']:.3f}, which no rounding of this value gives."
            )
    if any(not r["match_3dp"] for r in csv_rows):
        print()

    print("pass^1 against the paper (arXiv 2406.12045v1, Table 2)")
    paper_rows = []
    for (model, domain), pct in PAPER.items():
        ours = pass_hat_k(agentic.load_tau_runs(model, domain), [1])[1]
        paper_rows.append(
            [
                model,
                domain,
                f"{pct / 100:.3f}",
                f"{README[(model, domain)][0]:.3f}",
                f"{ours:.3f}",
                "matches README" if f"{ours:.3f}" == f"{README[(model, domain)][0]:.3f}" else "matches neither",
            ]
        )
    report.table(["model", "domain", "paper", "README", "recomputed", "saved runs"], paper_rows)
    print("  The saved runs reproduce the README leaderboard, not the paper's Table 2.")
    print("  The paper (June 2024) reports pass^1 only and has no Claude 3.5 Sonnet row; the saved")
    print("  runs were added to the repository in November 2024.")
    print()

    report.write_csv(out, csv_rows)
    summary = [
        f"{sum(r[-1] == 'PASS' for r in rows)}/{len(rows)} leaderboard values match at 3 decimals",
        "our pass^k equals tau_bench.run.display_metrics"
        if have_parent
        else "tau_bench not installed: parent function not compared",
        f"saved {report.rel(out)}",
    ]
    if not have_parent:
        ok = False
    return ok, summary


def main() -> int:
    report.header(
        "Step 1 of 2: recompute the pass^k leaderboard (no API key)",
        [
            f"data   {report.rel(agentic.TAU_DIR / 'historical_trajectories')}",
            "source tau-bench README at 59a200c and arXiv 2406.12045v1 Table 2",
        ],
    )
    ok, summary = run()
    for s in summary:
        report.status(ok, s) if s.endswith("decimals") else print(f"  {s}")
    print()
    print("RESULT:", "LEADERBOARD REPRODUCED" if ok else "SOME VALUES DID NOT MATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
