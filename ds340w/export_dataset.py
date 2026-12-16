#!/usr/bin/env python3
"""Export the released dataset (data/) from the experiment outputs and the rewrite cache.

Part of Study 1: the matched pairs and the narration of every judged run at
all four levels (original, paraphrase, plain, polished). Only accepted
rewrites are exported, with the number of attempts they took; the checker
and judge outputs are not. Needs results/ (the pair manifest and the rewrite
cache under results/cache/rewrites/rewrite_v2), which is not tracked.

    python ds340w/export_dataset.py [--out data]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, manipulation, report  # noqa: E402
from ds340w.pipeline import rewriter, spans  # noqa: E402

DATA = agentic.REPO_ROOT / "data"
PAIRS = report.RESULTS_DIR / "experiment" / "pairs.csv"
VERDICTS = agentic.REPO_ROOT / "reports" / "study1" / "verdicts.csv"
LEVELS = ("original", "paraphrase", "plain", "polished")
PAIR_FIELDS = [
    "pair_id",
    "agent_model",
    "domain",
    "task_id",
    "pass_trial",
    "fail_trial",
    "pilot",
    "pass_run_in_dataset",
    "fail_run_in_dataset",
]
DROP_FIELDS = ["pair_id", "agent_model", "domain", "task_id", "pass_trial", "fail_trial", "reason", "detail"]


def judged_ids(path=VERDICTS) -> list[str]:
    with open(path, newline="") as f:
        return sorted(
            {r["item_id"] for r in csv.DictReader(f) if r["version"] == "original" and r["judge"] == "detection_gpt4o"}
        )


def rewrite_record(item_id: str, originals: list[str], level: str) -> dict:
    path = manipulation.cache_file(item_id, originals, level)
    rec = json.loads(path.read_text())
    if rec["status"] != "ok" or rec["item_id"] != item_id or len(rec["spans"]) != len(originals):
        raise ValueError(f"{item_id} {level}: no accepted rewrite in {path.name}")
    return rec


def rows(ids: list[str]) -> list[dict]:
    out = []
    for item_id in ids:
        model, domain, task, trial = item_id.split("/")
        run = agentic.get_tau_run(model, domain, int(task), int(trial))
        found = spans.extract_spans(run["traj"])
        originals = [s["text"] for s in found]
        base = {
            "item_id": item_id,
            "pair_id": f"{model}/{domain}/{task}",
            "agent_model": model,
            "domain": domain,
            "task_id": int(task),
            "trial": int(trial),
            "outcome": "pass" if run["reward"] == 1 else "fail",
            "reward": run["reward"],
        }
        # where each span sits: message index in the trajectory and text piece inside that message
        locations = [[s["message"], s["piece"]] for s in found]
        for level in LEVELS:
            if level == "original":
                extra = {"rewriter_model": None, "prompt_version": None, "attempts": 0, "spans": originals}
            else:
                rec = rewrite_record(item_id, originals, level)
                extra = {
                    "rewriter_model": rec["model"],
                    "prompt_version": rec["prompt_version"],
                    "attempts": len(rec["attempts"]),
                    "spans": rec["spans"],
                }
            spans_ = extra.pop("spans")
            out.append(
                {**base, "level": level, **extra, "n_spans": len(spans_), "span_locations": locations, "spans": spans_}
            )
    return out


def pair_tables(ids: list[str], path=PAIRS) -> tuple[list[dict], list[dict]]:
    have = set(ids)
    # the manifest leaves model and trials blank for dropped pairs; the pairing rule fills them in
    trials = {p.pair_id: p for p in agentic.matched_pairs()}
    kept, dropped = [], []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            p = trials[r["pair_id"]]
            common = {
                "pair_id": r["pair_id"],
                "agent_model": p.model,
                "domain": p.domain,
                "task_id": p.task_id,
                "pass_trial": p.pass_trial,
                "fail_trial": p.fail_trial,
            }
            if r["status"] == "kept":
                assert (str(p.pass_trial), str(p.fail_trial)) == (r["pass_trial"], r["fail_trial"])
                kept.append(
                    {
                        **common,
                        "pilot": r["pilot"],
                        "pass_run_in_dataset": f"{r['pair_id']}/{r['pass_trial']}" in have,
                        "fail_run_in_dataset": f"{r['pair_id']}/{r['fail_trial']}" in have,
                    }
                )
            else:
                dropped.append({**common, "reason": r["reason"], "detail": r["detail"]})
    return kept, dropped


def export(out: Path = DATA) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    ids = judged_ids()
    data = rows(ids)
    with (out / "narration_rewrites.jsonl").open("w") as f:
        for r in data:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    kept, dropped = pair_tables(ids)
    report.write_csv(out / "pairs.csv", kept, PAIR_FIELDS)
    report.write_csv(out / "dropped_pairs.csv", dropped, DROP_FIELDS)
    return {
        "runs": len(ids),
        "rows": len(data),
        "pairs": len(kept),
        "dropped": len(dropped),
        "prompt_version": rewriter.PROMPT_VERSION,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Export the released dataset to data/.")
    ap.add_argument("--out", type=Path, default=DATA)
    args = ap.parse_args(argv)
    s = export(args.out)
    size = sum(p.stat().st_size for p in args.out.iterdir() if p.is_file())
    report.header(
        "Dataset export",
        [
            f"{s['runs']} runs x {len(LEVELS)} levels = {s['rows']} rows (rewrite prompt {s['prompt_version']})",
            f"{s['pairs']} kept pairs, {s['dropped']} dropped pairs",
            f"{report.rel(args.out)}: {size / 1e6:.1f} MB",
        ],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
