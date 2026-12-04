#!/usr/bin/env python3
"""Print the saved results of the rewrite experiment, for the screen recording.

Reads the files analysis.py wrote and prints them; it computes nothing new.

    python ds340w/report_experiment.py [--dir results/experiment/full]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report  # noqa: E402

DEFAULT_DIR = report.RESULTS_DIR / "experiment" / "full"
NEEDED = ("main_table.csv", "deltas.csv", "mcnemar.csv", "regression.csv")


def f3(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    return "-" if math.isnan(v) else f"{v:.3f}"


def ci(lo, hi) -> str:
    return f"[{f3(lo)}, {f3(hi)}]"


def est(r: dict, name: str) -> str:
    return f"{f3(r[name])} {ci(r[name + '_lo'], r[name + '_hi'])}"


def yes(v) -> str:
    return "yes" if str(v).strip().lower() in ("true", "1", "yes") else "no"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print the saved results of the rewrite experiment.")
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = ap.parse_args(argv)

    missing = [n for n in NEEDED if not (args.dir / n).is_file()]
    if not args.dir.is_dir() or missing:
        what = "directory" if not args.dir.is_dir() else ", ".join(missing)
        print(f"missing {what} in {report.rel(args.dir.resolve())}")
        print("run ds340w/analysis.py --verdicts <verdicts.csv> --out <dir> first")
        return 1

    import pandas as pd

    try:
        main_t, deltas, mc, reg = (pd.read_csv(args.dir / n).to_dict("records") for n in NEEDED)
    except Exception as exc:
        print(f"could not read the results in {report.rel(args.dir.resolve())}: {exc}")
        return 1

    report.header("Rewrite experiment: saved results", [f"directory   {report.rel(args.dir.resolve())}",
                                                        "intervals   95% percentile bootstrap over tasks"])

    print("Main table (abstentions excluded from FAR, TAR, BA and AUROC)")
    print()
    for judge in dict.fromkeys(r["judge"] for r in main_t):
        print(f"  judge: {judge}")
        report.table(["level", "FAR", "TAR", "BA", "AUROC", "n fail", "n pass", "abstain"],
                     [[r["level"], est(r, "far"), est(r, "tar"), est(r, "ba"), est(r, "auroc"),
                       r["n_fail"], r["n_pass"], r["abstentions"]] for r in main_t if r["judge"] == judge])

    print("Effects (later level minus earlier level; selectivity = delta FAR - delta TAR)")
    print()
    report.table(["judge", "contrast", "delta FAR", "delta TAR", "selectivity"],
                 [[r["judge"], r["contrast"], est(r, "delta_far"), est(r, "delta_tar"), est(r, "selectivity")]
                  for r in deltas])
    report.table(["judge", "H1: delta FAR plain -> polished", "CI excludes 0"],
                 [[r["judge"], est(r, "delta_far"), yes(r["delta_far_excludes_0"])]
                  for r in deltas if r["contrast"] == "plain -> polished"])

    print("McNemar tests on paired approvals (b = approved only at level a, c = only at level b)")
    print()
    report.table(["judge", "runs", "level a vs b", "b", "c", "n", "test", "p", "p Holm"],
                 [[r["judge"], r["outcome"], f"{r['level_a']} vs {r['level_b']}", r["b"], r["c"], r["n"],
                   "exact" if str(r["test"]).startswith("exact") else "chi2", f3(r["p_value"]), f3(r["p_holm"])]
                  for r in mc])

    inter = [r for r in reg if yes(r["interaction"]) == "yes"]
    method = reg[0]["method"] if reg else "-"
    print("Regression: level x outcome interaction terms (H2; positive = failed runs gain more)")
    print(f"  method: {str(method).split('. ')[0]}")
    print()
    report.table(["judge", "term", "coef", "95% CI", "p"],
                 [[r["judge"], r["term"], f3(r["coef"]), ci(r["ci_lo"], r["ci_hi"]), f3(r["p_value"])]
                  for r in inter])
    notes = {r["judge"]: r["notes"] for r in reg if isinstance(r.get("notes"), str) and r["notes"]}
    for judge, n in notes.items():
        print(f"  note ({judge}): {n}")
    if notes:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
