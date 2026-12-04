#!/usr/bin/env python3
"""Check that this checkout has the data and environment our scripts need.

Run from anywhere:

    python ds340w/verify_setup.py

Exit status 0 means every check passed. Nothing here needs a GPU, model
weights, an API key or network access.
"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

PASS, FAIL = "PASS", "FAIL"


def line(status: str, label: str, detail: str = "") -> bool:
    print(f"  [{status}] {label:<44s} {detail}")
    return status == PASS


def git(*args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args], cwd=REPO_ROOT, check=True,
            capture_output=True, text=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main() -> int:
    ok = True
    from ds340w import agentic

    sha = git("rev-parse", "--short", "HEAD") or "unknown"
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    print("=" * 72)
    print("DS 340W Group 9 - environment verification")
    print("=" * 72)
    print(f"  repo        {REPO_ROOT}")
    print(f"  git         {branch} @ {sha}")
    print(f"  python      {platform.python_version()}  ({sys.executable})")
    print()

    print("Agentic data: τ-bench and Who&When (third_party/)")
    for name, folder in (("τ-bench files match checksums", agentic.TAU_DIR), ("Who&When files match checksums", agentic.WW_DIR)):
        bad = agentic.checksum_failures(folder)
        ok &= line(PASS if not bad else FAIL, name, "unchanged from upstream" if not bad else f"{len(bad)} changed: {bad[:2]}")
    for m, d, n in (("gpt-4o", "retail", 460), ("gpt-4o", "airline", 200), ("claude-3.5-sonnet", "retail", 920), ("claude-3.5-sonnet", "airline", 400)):
        got = len(agentic.load_tau_runs(m, d))
        ok &= line(PASS if got == n else FAIL, f"τ-bench {m} {d}", f"n={got:<5d} expected={n}")
    pairs = len(agentic.matched_pairs())
    ok &= line(PASS if pairs == 174 else FAIL, "τ-bench matched pairs", f"n={pairs:<5d} expected=174")
    for split, n in (("Hand-Crafted", 58), ("Algorithm-Generated", 126)):
        got = len(agentic.load_whowhen(split))
        ok &= line(PASS if got == n else FAIL, f"Who&When {split}", f"n={got:<5d} expected={n}")
    print()

    print("RESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
