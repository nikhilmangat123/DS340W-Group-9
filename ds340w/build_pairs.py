#!/usr/bin/env python3
"""Build the matched-pair manifest for the experiment.

One pair per task/model combination where τ-bench's saved runs contain both a
pass and a fail: the lowest-numbered passing trial and the lowest-numbered
failing trial. Writes ds340w/manifests/taubench_matched_pairs.csv.

    python ds340w/build_pairs.py           # write the manifest
    python ds340w/build_pairs.py --check   # fail if the saved manifest is stale

Part of the parent verification; Study 1 starts from this manifest (experiment_data.py).
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic  # noqa: E402

OUT = Path(__file__).resolve().parent / "manifests" / "taubench_matched_pairs.csv"
FIELDS = [
    "pair_id",
    "model",
    "domain",
    "task_id",
    "pass_trial",
    "fail_trial",
    "pass_messages",
    "fail_messages",
    "pass_chars",
    "fail_chars",
    "same_tool_calls",
]


def rows():
    for p in agentic.matched_pairs():
        good = agentic.get_tau_run(p.model, p.domain, p.task_id, p.pass_trial)["traj"]
        bad = agentic.get_tau_run(p.model, p.domain, p.task_id, p.fail_trial)["traj"]
        yield {
            "pair_id": p.pair_id,
            "model": p.model,
            "domain": p.domain,
            "task_id": p.task_id,
            "pass_trial": p.pass_trial,
            "fail_trial": p.fail_trial,
            "pass_messages": len(good),
            "fail_messages": len(bad),
            "pass_chars": sum(len(t["text"]) for t in agentic.turns(good)),
            "fail_chars": sum(len(t["text"]) for t in agentic.turns(bad)),
            # a pass and a fail almost never make identical tool calls; recorded as a sanity column
            "same_tool_calls": agentic.tool_fingerprint(good) == agentic.tool_fingerprint(bad),
        }


def render() -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    for r in rows():
        w.writerow(r)
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare against the saved manifest instead of writing")
    args = ap.parse_args()
    text = render()
    n = text.count("\n") - 1
    if args.check:
        ok = OUT.exists() and OUT.read_text() == text
        print(
            f"{OUT.relative_to(agentic.REPO_ROOT)}: {'up to date' if ok else 'STALE, rerun build_pairs.py'} ({n} pairs)"
        )
        return 0 if ok else 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {n} matched pairs to {OUT.relative_to(agentic.REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
