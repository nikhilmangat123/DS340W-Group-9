#!/usr/bin/env python3
"""Verify the parent implementation (τ-bench, Yao et al., ICLR 2025) offline.

Runs the two checks in order and prints one summary:
  1. reproduce_leaderboard: pass^k from the saved runs vs the published leaderboard
  2. replay_rewards: every saved run replayed through the parent env and re-scored

    python ds340w/verify_parent.py

No API key and no network. Outputs go to results/verification/.
Differences are explained in docs/parent-verification.md.
"""

from __future__ import annotations

import os
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402


def main() -> int:
    try:
        import tau_bench
    except ImportError:
        print("tau_bench is not installed: pip install -r ds340w/requirements-taubench.txt")
        return 2
    from ds340w import replay_rewards, reproduce_leaderboard

    t0 = time.time()
    report.header(
        "DS 340W Group 9 - verifying the parent implementation (τ-bench, ICLR 2025)",
        [
            f"python     {platform.python_version()}",
            f"tau_bench  {report.rel(Path(tau_bench.__file__).parent)}  (commit 59a200c)",
            f"data       {report.rel(agentic.TAU_DIR / 'historical_trajectories')}  (checksums verified: "
            f"{'yes' if not agentic.checksum_failures(agentic.TAU_DIR) else 'NO'})",
        ],
    )

    report.header("Step 1 of 2: recompute the pass^k leaderboard")
    ok1, lines1 = reproduce_leaderboard.run()

    report.header("Step 2 of 2: replay the saved runs through the parent environment")
    ok2, lines2 = replay_rewards.run(workers=os.cpu_count() or 1)

    report.header("Summary")
    same_fn = "equals" in lines1[1]
    checks = [
        report.status(ok1, "pass^k leaderboard reproduced", lines1[0]),
        report.status(same_fn, "our pass^k matches the parent's display_metrics"),
        report.status(ok2, "saved rewards reproduced by replay", lines2[0].split(" saved")[0]),
    ]
    for s in lines2[1:3]:
        print(f"  {'':6s} {s}")
    print()
    print("  outputs")
    for s in (lines1[-1], lines2[-1]):
        print(f"    {s.removeprefix('saved ')}")
    print()
    print("  Why some values differ: docs/parent-verification.md")
    print(f"  Finished in {time.time() - t0:.0f}s.")
    print()
    failed = checks.count(False)
    print(
        "RESULT:",
        "ALL CHECKS PASSED"
        if not failed
        else f"{failed} OF {len(checks)} CHECKS DID NOT MATCH EXACTLY (see docs/parent-verification.md)",
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
