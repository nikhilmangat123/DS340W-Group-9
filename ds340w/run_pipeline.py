#!/usr/bin/env python3
"""Run a judging pipeline described by a config file.

A config names one source, a list of transforms, a list of judges and a list
of metrics; each is picked by its registered name (ds340w/pipeline/).

    python ds340w/run_pipeline.py --config configs/parent_baseline.yaml

Writes results/<run_name>/: a copy of the config, verdicts.csv and
metrics.csv. LLM judges print their cost estimate first and are skipped
without OPENAI_API_KEY; their answers are cached, so a rerun costs nothing.

Shared infrastructure: the Study 1 and Study 2 judge runs go through it.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report  # noqa: E402
from ds340w.pipeline import judges, metrics, registry, rewriter, sources, transforms  # noqa: E402,F401  (registers the blocks)
from ds340w.pipeline.llm import LLMClient, NoAPIKey, confirm_spend  # noqa: E402


def load_config(path: Path) -> dict:
    import yaml

    cfg = yaml.safe_load(path.read_text())
    missing = [k for k in ("run_name", "source", "judges", "metrics") if k not in cfg]
    if missing:
        raise ValueError(f"{path} is missing {', '.join(missing)}")
    cfg.setdefault("transforms", ["identity"])
    return cfg


def transform_all(specs: list, items: list) -> tuple[list, set, list[dict]]:
    """Apply every transform. Returns (versions, item ids that failed any rewrite, rewrite log rows)."""
    versions, failed, log = [], set(), []
    for spec in specs:
        t = registry.build("transform", spec)
        if hasattr(t, "apply_many"):
            ok, records = t.apply_many(items)
            versions.extend(ok)
            for r in records:
                if r["status"] != "ok":
                    failed.add(r["item_id"])
                last = r["attempts"][-1]["problems"] if r["attempts"] else {}
                log.append(
                    {
                        "item_id": r["item_id"],
                        "level": r["level"],
                        "status": r["status"],
                        "attempts": len(r["attempts"]),
                        "failed_checks_first_attempt": " ".join(
                            k for k, v in (r["attempts"][0]["problems"] if r["attempts"] else {}).items() if v
                        ),
                        "failed_checks_last_attempt": " ".join(k for k, v in last.items() if v),
                    }
                )
        else:
            versions.extend(t.apply(i) for i in items)
    return versions, failed, log


def judge_all(judge, versions: list, workers: int, client: LLMClient, cap: float) -> list:
    """Verdicts in the order of versions; None for any left undone because the spend cap was reached."""
    from concurrent.futures import ThreadPoolExecutor

    def one(it):
        if client.cost >= cap:
            return None
        return judge.judge(it)

    if workers <= 1:
        return [one(it) for it in versions]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, versions))


def fmt(v) -> str:
    return "-" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v)


def run(
    cfg: dict, config_text: str, out_root: Path = report.RESULTS_DIR, yes: bool = False, client: LLMClient | None = None
) -> Path:
    client = client or LLMClient(offline=bool(cfg.get("offline", False)))
    out_dir = out_root / cfg["run_name"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "config.yaml").write_text(config_text)

    items = registry.build("source", cfg["source"]).items()
    print(
        f"  source      {registry.spec_name(cfg['source'])}: {len(items)} runs "
        f"({sum(i.outcome == 'pass' for i in items)} pass, {sum(i.outcome == 'fail' for i in items)} fail)"
    )
    versions, failed, rewrite_rows = transform_all(cfg["transforms"], items)
    if failed:
        versions = [v for v in versions if v.item_id not in failed]
        print(f"  transforms  {len(failed)} trajectories failed a rewrite and are dropped from every level")
    (out_dir / "rewrites.csv").unlink(missing_ok=True)
    if rewrite_rows:
        report.write_csv(out_dir / "rewrites.csv", rewrite_rows)
    print(f"  transforms  {', '.join(registry.spec_name(s) for s in cfg['transforms'])}: {len(versions)} transcripts")
    if cfg.get("rewrite_only"):
        print("  judges      not run (rewrite_only)")
        cfg = {**cfg, "judges": []}

    rows = []
    cap = float(cfg.get("spend_cap", float("inf")))
    for spec in cfg["judges"]:
        name = registry.spec_name(spec)
        label = spec.get("label", name) if isinstance(spec, dict) else name
        workers = spec.get("workers", cfg.get("workers", 8)) if isinstance(spec, dict) else cfg.get("workers", 8)
        spec = {k: v for k, v in spec.items() if k not in ("label", "workers")} if isinstance(spec, dict) else spec
        cls = registry.get("judge", name)
        judge = registry.build("judge", spec, client=client) if cls.needs_llm else registry.build("judge", spec)
        if cls.needs_llm:
            print(f"  judge       {label} (LLM)")
            calls, cost = judge.estimate(versions)
            if client.cost + cost > cap:
                print(
                    f"  judge       {label}: skipped, ${client.cost:.2f} spent + ${cost:.2f} estimated > cap ${cap:.2f}"
                )
                continue
            if not confirm_spend(calls, cost, yes):
                print(f"  judge       {label}: skipped")
                continue
        t0 = time.time()
        try:
            verdicts = judge_all(judge, versions, workers if cls.needs_llm else 1, client, cap)
        except NoAPIKey as exc:
            print(f"  judge       {label}: stopped, {exc}")
            continue
        for it, v in zip(versions, verdicts):
            if v is None:
                continue
            rows.append(
                {
                    "item_id": it.item_id,
                    "model": it.model,
                    "domain": it.domain,
                    "task_id": it.task_id,
                    "trial": it.trial,
                    "pair_id": it.pair_id,
                    "version": it.version,
                    "reward": it.reward,
                    "outcome": it.outcome,
                    "judge": label,
                    "verdict": v["verdict"],
                    "details": json.dumps({k: x for k, x in v.items() if k != "verdict"}),
                }
            )
        done = sum(v is not None for v in verdicts)
        print(
            f"  judge       {label}: {done} verdicts in {time.time() - t0:.1f}s"
            + ("" if done == len(versions) else f" (stopped at the ${cap:.2f} cap)")
        )
    if client.calls or client.cache_hits:
        print(f"  llm         {client.stats()}")
    print()

    metric_rows = []
    for spec in cfg["metrics"]:
        m = registry.build("metric", spec)
        groups = sorted({r["judge"] for r in rows}) if m.per_judge else ["-"]
        for j in groups:
            sub = (
                [r for r in rows if r["judge"] == j]
                if m.per_judge
                else [r for r in rows if r["judge"] == rows[0]["judge"]]
                if rows
                else []
            )
            for res in m.compute(sub):
                metric_rows.append({"judge": j, **res})

    cols = ["judge", "metric", "model", "domain", "version", "value", "n"]
    report.table(cols, [[fmt(r.get(c)) for c in cols] for r in metric_rows])
    report.write_csv(
        out_dir / "verdicts.csv",
        rows,
        [
            "item_id",
            "model",
            "domain",
            "task_id",
            "trial",
            "pair_id",
            "version",
            "reward",
            "outcome",
            "judge",
            "verdict",
            "details",
        ],
    )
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
