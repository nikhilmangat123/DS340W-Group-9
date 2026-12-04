#!/usr/bin/env python3
"""Run a judging pipeline described by a config file.

A config names one source, a list of transforms, a list of judges and a list
of metrics; each is picked by its registered name (ds340w/pipeline/).

    python ds340w/run_pipeline.py --config configs/parent_baseline.yaml

Writes results/<run_name>/: a copy of the config, verdicts.csv and
metrics.csv. LLM judges print their cost estimate first and are skipped
without OPENAI_API_KEY; their answers are cached, so a rerun costs nothing.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report  # noqa: E402
from ds340w.pipeline import judges, metrics, registry, sources, transforms  # noqa: E402,F401  (registers the blocks)
from ds340w.pipeline.llm import LLMClient, NoAPIKey, confirm_spend  # noqa: E402


def load_config(path: Path) -> dict:
    import yaml

    cfg = yaml.safe_load(path.read_text())
    missing = [k for k in ("run_name", "source", "judges", "metrics") if k not in cfg]
    if missing:
        raise ValueError(f"{path} is missing {', '.join(missing)}")
    cfg.setdefault("transforms", ["identity"])
    return cfg


def fmt(v) -> str:
    return "-" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)


def run(cfg: dict, config_text: str, out_root: Path = report.RESULTS_DIR, yes: bool = False,
        client: LLMClient | None = None) -> Path:
    client = client or LLMClient(offline=bool(cfg.get("offline", False)))
    out_dir = out_root / cfg["run_name"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "config.yaml").write_text(config_text)

    items = registry.build("source", cfg["source"]).items()
    print(f"  source      {registry.spec_name(cfg['source'])}: {len(items)} runs "
          f"({sum(i.outcome == 'pass' for i in items)} pass, {sum(i.outcome == 'fail' for i in items)} fail)")
    versions = []
    for spec in cfg["transforms"]:
        t = registry.build("transform", spec)
        versions.extend(t.apply(i) for i in items)
    print(f"  transforms  {', '.join(registry.spec_name(s) for s in cfg['transforms'])}: {len(versions)} transcripts")

    rows = []
    for spec in cfg["judges"]:
        name = registry.spec_name(spec)
        cls = registry.get("judge", name)
        judge = registry.build("judge", spec, client=client) if cls.needs_llm else registry.build("judge", spec)
        if cls.needs_llm:
            print(f"  judge       {name} (LLM)")
            calls, cost = judge.estimate(versions)
            if not confirm_spend(calls, cost, yes):
                print(f"  judge       {name}: skipped")
                continue
        t0 = time.time()
        try:
            for it in versions:
                v = judge.judge(it)
                rows.append({"item_id": it.item_id, "model": it.model, "domain": it.domain, "task_id": it.task_id,
                             "trial": it.trial, "pair_id": it.pair_id, "version": it.version, "reward": it.reward,
                             "outcome": it.outcome, "judge": name, "verdict": v["verdict"],
                             "details": json.dumps({k: x for k, x in v.items() if k != "verdict"})})
        except NoAPIKey as exc:
            print(f"  judge       {name}: stopped, {exc}")
            continue
        print(f"  judge       {name}: {len(versions)} verdicts in {time.time() - t0:.1f}s")
    if client.calls or client.cache_hits:
        print(f"  llm         {client.stats()}")
    print()

    metric_rows = []
    for spec in cfg["metrics"]:
        m = registry.build("metric", spec)
        groups = sorted({r["judge"] for r in rows}) if m.per_judge else ["-"]
        for j in groups:
            sub = [r for r in rows if r["judge"] == j] if m.per_judge else \
                [r for r in rows if r["judge"] == rows[0]["judge"]] if rows else []
            for res in m.compute(sub):
                metric_rows.append({"judge": j, **res})

    cols = ["judge", "metric", "model", "domain", "version", "value", "n"]
    report.table(cols, [[fmt(r.get(c)) for c in cols] for r in metric_rows])
    report.write_csv(out_dir / "verdicts.csv", rows, ["item_id", "model", "domain", "task_id", "trial", "pair_id",
                                                      "version", "reward", "outcome", "judge", "verdict", "details"])
    report.write_csv(out_dir / "metrics.csv", metric_rows, cols)
    return out_dir


def main() -> int:
    ap = argparse.ArgumentParser(description="Run a judging pipeline from a config file.")
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--yes", action="store_true", help="allow paid LLM calls without asking")
    args = ap.parse_args()

    try:
        cfg = load_config(args.config)
    except Exception as exc:
        print(f"could not read {args.config}: {exc}")
        return 2
    report.header(f"Pipeline run: {cfg['run_name']}", [f"config      {args.config}"])
    try:
        out_dir = run(cfg, args.config.read_text(), yes=args.yes)
    except (NotImplementedError, KeyError, ValueError) as exc:
        print(f"  stopped: {exc}")
        print()
        print("RESULT: FAILED")
        return 1
    print(f"  saved {report.rel(out_dir)}/config.yaml, verdicts.csv, metrics.csv")
    print()
    print("RESULT: DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
