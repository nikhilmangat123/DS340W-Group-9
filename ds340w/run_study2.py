#!/usr/bin/env python3
"""Run Study 2 (docs/study2-plan.md): two judge changes, failure types, manipulation check.

    python ds340w/run_study2.py --stage judges --yes     # narration-blind and check-then-judge, both models
    python ds340w/run_study2.py --stage failure_types    # heuristic failure categories, no API
    python ds340w/run_study2.py --stage lexical          # Study 1 manipulation check, word counts, no API
    python ds340w/run_study2.py --stage rating           # blind A/B rating with claude -p (subscription)
    python ds340w/run_study2.py --stage cue --yes        # exploratory cue control (addendum), cap $5
    python ds340w/run_study2.py --stage analysis         # tables, tests and the figure
    python ds340w/run_study2.py --yes                    # all of the above in this order

Every model call is cached, so a rerun only does what is missing. Study 2
OpenAI spend goes into results/experiment/spend.json under "study2" and is
capped at $15. Outputs go to results/experiment/study2/.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report, run_experiment  # noqa: E402
from ds340w.pipeline.llm import LLMClient, have_key  # noqa: E402

ROOT = run_experiment.ROOT
OUT = ROOT / "study2"
CONFIG = report.RESULTS_DIR.parent / "configs" / "study2.yaml"
STUDY1 = ROOT / "full" / "verdicts.csv"
CAP = 15.0
CUE_CONFIG = report.RESULTS_DIR.parent / "configs" / "study2_cue.yaml"
CUE_CAP = 5.0


def log(msg: str) -> None:
    run_experiment.log(f"study2 {msg}")


def spent(prefix: str = "study2") -> float:
    p = ROOT / "spend.json"
    parts = json.loads(p.read_text())["parts"] if p.exists() else []
    return sum(x["usd"] for x in parts if x["what"].startswith(prefix))


def stage_judges(yes: bool, smoke: int = 0) -> None:
    import yaml
    from ds340w import run_pipeline

    text = CONFIG.read_text()
    cfg = yaml.safe_load(text)
    cfg["spend_cap"] = min(float(cfg.get("spend_cap", CAP)), CAP) - spent()
    if smoke:
        # a few runs of each outcome to check the answer format; the same requests are reused by the full run
        cfg["run_name"] = "study2/smoke"
        cfg["source"] = {**cfg["source"], "limit": smoke}
    client = LLMClient()
    report.header("Study 2: judges", [f"config {report.rel(CONFIG)}",
                                      f"Study 2 OpenAI spent so far ${spent():.2f}, cap ${CAP:.2f}"])
    try:
        run_pipeline.run(cfg, text, out_root=ROOT, yes=yes, client=client)
    finally:
        run_experiment.add_spend(client.cost, f"study2 judges{' smoke' if smoke else ''} ({client.calls} calls)")
    log(f"judges{' smoke' if smoke else ''}: {client.stats()}; Study 2 OpenAI spend ${spent():.2f}")


def stage_cue(yes: bool) -> None:
    import yaml
    from ds340w import run_pipeline

    text = CUE_CONFIG.read_text()
    cfg = yaml.safe_load(text)
    cfg["spend_cap"] = min(float(cfg.get("spend_cap", CUE_CAP)), CUE_CAP) - spent("study2 cue")
    client = LLMClient()
    report.header("Study 2: cue control (exploratory)", [f"config {report.rel(CUE_CONFIG)}",
                                                          f"cue control spent so far ${spent('study2 cue'):.2f}, "
                                                          f"cap ${CUE_CAP:.2f}"])
    try:
        run_pipeline.run(cfg, text, out_root=ROOT, yes=yes, client=client)
    finally:
        run_experiment.add_spend(client.cost, f"study2 cue judges ({client.calls} calls)")
    log(f"cue control: {client.stats()}; Study 2 OpenAI spend ${spent():.2f}")


def stage_failure_types() -> None:
    from ds340w import failure_types

    failure_types.main(["--out", str(OUT / "failure_types.csv")])
    log("failure types written")


def stage_lexical(rate: bool = False) -> None:
    from ds340w import manipulation

    manipulation.main(["--out", str(OUT)] + (["--rate"] if rate else []))
    log("manipulation check written" + (" (with blind rating)" if rate else " (lexical only)"))


def stage_analysis() -> None:
    from ds340w import study2

    study2.write_outputs(STUDY1, OUT / "verdicts.csv", OUT / "failure_types.csv", OUT)
    log(f"analysis written to {report.rel(OUT)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Study 2.")
    ap.add_argument("--stage", choices=["all", "judges", "cue", "failure_types", "lexical", "rating", "analysis"],
                    default="all")
    ap.add_argument("--yes", action="store_true", help="allow paid OpenAI calls without asking")
    ap.add_argument("--smoke", type=int, default=0, help="judge only the first N pairs (format check)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.stage in ("all", "judges"):
        if not have_key():
            print("OPENAI_API_KEY is not set: the judges cannot run. Export it and try again.")
            return 2
        stage_judges(args.yes, args.smoke)
        if args.smoke:
            return 0
    if args.stage == "cue":
        if not have_key():
            print("OPENAI_API_KEY is not set: the judges cannot run. Export it and try again.")
            return 2
        stage_cue(args.yes)
    if args.stage in ("all", "failure_types"):
        stage_failure_types()
    if args.stage in ("all", "lexical", "rating"):
        stage_lexical(rate=args.stage in ("all", "rating"))
    if args.stage in ("all", "analysis"):
        stage_analysis()
    return 0


if __name__ == "__main__":
    sys.exit(main())
