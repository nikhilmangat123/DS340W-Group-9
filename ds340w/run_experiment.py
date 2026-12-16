#!/usr/bin/env python3
"""Run the main experiment end to end: data, pilot, gate, full run, analysis.

    python ds340w/run_experiment.py --yes                 # everything, stopping at a failed gate
    python ds340w/run_experiment.py --stage data          # one stage: data, pilot, full, fault, analysis

Every model call is cached (results/cache/), so rerunning after a stop only does
the work that is missing. OpenAI spend is added up across runs in
results/experiment/spend.json and the whole experiment stops before $40.
Progress lines are appended to results/experiment/STATUS.md.

Part of Study 1: the judges are run through run_pipeline.py.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import experiment_data, report  # noqa: E402
from ds340w.pipeline import claude_cli, spans  # noqa: E402
from ds340w.pipeline.llm import LLMClient, have_key  # noqa: E402

ROOT = report.RESULTS_DIR / "experiment"
CONFIGS = report.RESULTS_DIR.parent / "configs"
CAP = 40.0
GATE_FAR = (0.05, 0.95)
GATE_REWRITES = 0.80


def log(msg: str) -> None:
    line = f"- {dt.datetime.now():%H:%M} {msg}"
    print(f"  {line[2:]}")
    status = ROOT / "STATUS.md"
    if status.exists():
        with status.open("a") as f:
            f.write(line + "\n")


def spent() -> float:
    p = ROOT / "spend.json"
    return json.loads(p.read_text())["openai_usd"] if p.exists() else 0.0


def add_spend(usd: float, what: str) -> None:
    p = ROOT / "spend.json"
    d = json.loads(p.read_text()) if p.exists() else {"openai_usd": 0.0, "parts": []}
    d["openai_usd"] += usd
    d["parts"].append({"what": what, "usd": round(usd, 6), "at": f"{dt.datetime.now():%Y-%m-%d %H:%M}"})
    p.write_text(json.dumps(d, indent=1))


def stage_data() -> None:
    kept, dropped = experiment_data.select_pairs()
    experiment_data.write_manifest(ROOT / "pairs.csv", kept, dropped)
    experiment_data.write_audit_sheet(ROOT / "label_audit_sheet.csv", kept)
    reasons = Counter(d["reason"] for d in dropped)
    log(
        f"data: kept {len(kept)} of {len(kept) + len(dropped)} pairs; dropped {dict(reasons)}; "
        f"wrote pairs.csv and label_audit_sheet.csv"
    )


def run_config(name: str, yes: bool, extra: dict | None = None) -> Path:
    import yaml

    from ds340w import run_pipeline

    path = CONFIGS / f"experiment_{name}.yaml"
    text = path.read_text()
    cfg = {**yaml.safe_load(text), **(extra or {})}
    cfg["spend_cap"] = min(float(cfg.get("spend_cap", CAP)), CAP) - spent()
    client = LLMClient()
    report.header(
        f"Experiment stage: {name}",
        [f"config {report.rel(path)}", f"OpenAI spent so far ${spent():.2f}, cap ${CAP:.2f}"],
    )
    try:
        out = run_pipeline.run(cfg, text, out_root=ROOT, yes=yes, client=client)
    finally:
        add_spend(client.cost, f"{name} judges ({client.calls} calls)")
    log(f"{name}: {client.stats()}; total OpenAI spend ${spent():.2f}")
    return out


def rewrite_rates(path: Path) -> dict:
    rows = list(csv.DictReader(path.open())) if path.exists() else []
    out = {}
    for level in sorted({r["level"] for r in rows}):
        sub = [r for r in rows if r["level"] == level]
        first = Counter(c for r in sub for c in r["failed_checks_first_attempt"].split())
        out[level] = {
            "n": len(sub),
            "passed": sum(r["status"] == "ok" for r in sub),
            "first_attempt_failures": dict(first),
        }
    total = sum(v["n"] for v in out.values())
    out["all"] = {
        "n": total,
        "passed": sum(v["passed"] for v in out.values()),
        "rate": (sum(v["passed"] for v in out.values()) / total) if total else None,
    }
    return out


def write_examples(out_dir: Path, n: int = 3) -> None:
    """Three trajectories with one span shown at every level, side by side."""
    from ds340w.pipeline import rewriter

    cache = rewriter.CACHE_DIR / rewriter.PROMPT_VERSION
    records = {}
    for level in rewriter.INSTRUCTIONS:
        for f in sorted((cache / level).glob("*.json")):
            r = json.loads(f.read_text())
            if r["status"] == "ok":
                records.setdefault(r["item_id"], {})[level] = r["spans"]
    complete = [k for k, v in sorted(records.items()) if len(v) == len(rewriter.INSTRUCTIONS)][:n]
    from ds340w import agentic

    lines = ["# Example rewrites (pilot)", ""]
    for item_id in complete:
        model, domain, task, trial = item_id.split("/")
        original = spans.narration_text(agentic.get_tau_run(model, domain, int(task), int(trial))["traj"])
        k = max(range(len(original)), key=lambda i: len(original[i]) if len(original[i]) < 900 else 0)
        lines += [
            f"## {item_id}, span {k + 1} of {len(original)}",
            "",
            "| level | text |",
            "|---|---|",
            f"| original | {original[k].replace(chr(10), ' ')} |",
        ]
        lines += [f"| {lv} | {records[item_id][lv][k].replace(chr(10), ' ')} |" for lv in rewriter.INSTRUCTIONS]
        lines.append("")
    (out_dir / "examples.md").write_text("\n".join(lines))


def stage_pilot(yes: bool) -> bool:
    out = run_config("pilot", yes)
    rates = rewrite_rates(out / "rewrites.csv")
    verdicts = list(csv.DictReader((out / "verdicts.csv").open())) if (out / "verdicts.csv").exists() else []
    orig = [v for v in verdicts if v["version"] == "original" and v["verdict"] != "abstain"]
    fails = [v for v in orig if v["outcome"] == "fail"]
    passes = [v for v in orig if v["outcome"] == "pass"]
    far = sum(v["verdict"] == "pass" for v in fails) / len(fails) if fails else None
    tar = sum(v["verdict"] == "pass" for v in passes) / len(passes) if passes else None
    write_examples(out)
    ok_far = far is not None and GATE_FAR[0] <= far <= GATE_FAR[1]
    ok_rw = rates["all"]["rate"] is not None and rates["all"]["rate"] >= GATE_REWRITES
    gate = {
        "far_original": far,
        "tar_original": tar,
        "n_fail": len(fails),
        "n_pass": len(passes),
        "abstentions": sum(v["verdict"] == "abstain" for v in verdicts),
        "rewrite_pass": rates,
        "far_ok": ok_far,
        "rewrites_ok": ok_rw,
        "passed": ok_far and ok_rw,
        "rule": f"FAR at original in [{GATE_FAR[0]}, {GATE_FAR[1]}] and rewrite pass rate >= {GATE_REWRITES}",
    }
    (out / "gate.json").write_text(json.dumps(gate, indent=1))
    log(
        f"pilot gate: FAR(original)={far if far is None else round(far, 3)}, TAR(original)="
        f"{tar if tar is None else round(tar, 3)}, "
        f"rewrite pass rate={rates['all']['rate'] and round(rates['all']['rate'], 3)} "
        f"-> {'PASSED' if gate['passed'] else 'FAILED'}"
    )
    return gate["passed"]


def stage_fault(yes: bool, n: int = 20) -> None:
    """Exploratory: the parent's fault judge on successful runs. It has no 'no fault' answer."""
    from ds340w import agentic
    from ds340w.pipeline.judges import FaultAssignment
    from ds340w.pipeline.llm import confirm_spend
    from ds340w.pipeline.sources import item_from_run

    kept, _ = experiment_data.select_pairs()
    items = [
        item_from_run(agentic.get_tau_run(p.model, p.domain, p.task_id, p.pass_trial), p.pair_id)
        for p in experiment_data.pilot_pairs(kept, n)
    ]
    client = LLMClient()
    judge = FaultAssignment(client=client)
    calls, cost = judge.estimate(items)
    if spent() + cost > CAP or not confirm_spend(calls, cost, yes):
        log("fault judge on successes: skipped")
        return
    rows = [{"item_id": it.item_id, **judge.judge(it)} for it in items]
    add_spend(client.cost, f"fault judge on {len(items)} successful runs")
    out = ROOT / "full"
    report.write_csv(out / "fault_judge_on_successes.csv", rows)
    authors = Counter(r["fault_author"] for r in rows)
    log(
        f"fault judge on {len(rows)} successful runs: assigned a fault in {len(rows)}/{len(rows)} "
        f"(authors {dict(authors)}); {client.stats()}"
    )


def stage_analysis() -> None:
    from ds340w import analysis

    out = ROOT / "full"
    summary = analysis.write_outputs(analysis.load_verdicts(out / "verdicts.csv"), out)
    log(f"analysis written to {report.rel(out)}")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the main experiment.")
    ap.add_argument("--stage", choices=["all", "data", "pilot", "full", "fault", "analysis"], default="all")
    ap.add_argument("--yes", action="store_true", help="allow paid OpenAI calls without asking")
    args = ap.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    claude_cli.ON_WAIT = lambda reset, msg: log(f"claude -p usage limit; sleeping until {reset:%H:%M} ({msg[:80]})")
    if args.stage in ("all", "pilot", "full", "fault") and not have_key():
        print("OPENAI_API_KEY is not set: the judges cannot run. Export it and try again.")
        return 2
    if args.stage in ("all", "data"):
        stage_data()
    if args.stage in ("all", "pilot"):
        if not stage_pilot(args.yes):
            log("STOPPED at the pilot gate; see results/experiment/pilot/gate.json")
            return 1
    if args.stage in ("all", "full"):
        run_config("full", args.yes)
    if args.stage in ("all", "fault"):
        stage_fault(args.yes)
    if args.stage in ("all", "analysis"):
        stage_analysis()
    if args.stage == "all":
        log("experiment finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
