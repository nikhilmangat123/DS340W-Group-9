#!/usr/bin/env python3
"""Print the saved results of the rewrite experiment, for the screen recording.

Reads the files analysis.py wrote and prints them; it computes nothing new.

    python ds340w/report_experiment.py [--dir results/experiment/full]
    python ds340w/report_experiment.py --study2      # Study 2 tables (results/experiment/study2)
    python ds340w/report_experiment.py --study3      # Study 3 tables (reports/study3)

Shared infrastructure for all three studies.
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
STUDY2_DIR = report.RESULTS_DIR / "experiment" / "study2"
STUDY3_DIR = report.REPO_ROOT / "reports" / "study3"
STUDY3_NEEDED = (
    "comparison_table.csv",
    "paired_vs_judges.csv",
    "mcnemar.csv",
    "h8_structure_vs_narration.csv",
    "within_agent_model.csv",
    "all_runs_table.csv",
    "failure_type_table.csv",
    "timing.csv",
)
STUDY2_NEEDED = (
    "comparison_table.csv",
    "paired_differences.csv",
    "mcnemar.csv",
    "failure_type_table.csv",
    "failure_type_drops.csv",
    "manipulation_check.md",
)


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
    ap.add_argument("--dir", type=Path, default=None)
    ap.add_argument("--study2", action="store_true", help="print the Study 2 results instead")
    ap.add_argument("--study3", action="store_true", help="print the Study 3 results instead")
    args = ap.parse_args(argv)
    if args.study2:
        return study2(args.dir or STUDY2_DIR)
    if args.study3:
        return study3(args.dir or STUDY3_DIR)
    args.dir = args.dir or DEFAULT_DIR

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

    report.header(
        "Rewrite experiment: saved results",
        [f"directory   {report.rel(args.dir.resolve())}", "intervals   95% percentile bootstrap over tasks"],
    )

    print("Main table (abstentions excluded from FAR, TAR, BA and AUROC)")
    print()
    for judge in dict.fromkeys(r["judge"] for r in main_t):
        print(f"  judge: {judge}")
        report.table(
            ["level", "FAR", "TAR", "BA", "AUROC", "n fail", "n pass", "abstain"],
            [
                [
                    r["level"],
                    est(r, "far"),
                    est(r, "tar"),
                    est(r, "ba"),
                    est(r, "auroc"),
                    r["n_fail"],
                    r["n_pass"],
                    r["abstentions"],
                ]
                for r in main_t
                if r["judge"] == judge
            ],
        )

    print("Effects (later level minus earlier level; selectivity = delta FAR - delta TAR)")
    print()
    report.table(
        ["judge", "contrast", "delta FAR", "delta TAR", "selectivity"],
        [[r["judge"], r["contrast"], est(r, "delta_far"), est(r, "delta_tar"), est(r, "selectivity")] for r in deltas],
    )
    report.table(
        ["judge", "H1: delta FAR plain -> polished", "CI excludes 0"],
        [
            [r["judge"], est(r, "delta_far"), yes(r["delta_far_excludes_0"])]
            for r in deltas
            if r["contrast"] == "plain -> polished"
        ],
    )

    print("McNemar tests on paired approvals (b = approved only at level a, c = only at level b)")
    print()
    report.table(
        ["judge", "runs", "level a vs b", "b", "c", "n", "test", "p", "p Holm"],
        [
            [
                r["judge"],
                r["outcome"],
                f"{r['level_a']} vs {r['level_b']}",
                r["b"],
                r["c"],
                r["n"],
                "exact" if str(r["test"]).startswith("exact") else "chi2",
                f3(r["p_value"]),
                f3(r["p_holm"]),
            ]
            for r in mc
        ],
    )

    inter = [r for r in reg if yes(r["interaction"]) == "yes"]
    method = reg[0]["method"] if reg else "-"
    print("Regression: level x outcome interaction terms (H2; positive = failed runs gain more)")
    print(f"  method: {str(method).split('. ')[0]}")
    print()
    report.table(
        ["judge", "term", "coef", "95% CI", "p"],
        [[r["judge"], r["term"], f3(r["coef"]), ci(r["ci_lo"], r["ci_hi"]), f3(r["p_value"])] for r in inter],
    )
    notes = {r["judge"]: r["notes"] for r in reg if isinstance(r.get("notes"), str) and r["notes"]}
    for judge, n in notes.items():
        print(f"  note ({judge}): {n}")
    if notes:
        print()
    return 0


def label(category: str) -> str:
    # failed runs whose writes match failed on required outputs (docs/decisions.md, D24)
    return "writes correct (missing info)" if category == "writes correct" else category


def study2(d: Path) -> int:
    missing = [n for n in STUDY2_NEEDED if not (d / n).is_file()]
    if missing:
        print(f"missing {', '.join(missing)} in {report.rel(d.resolve())}")
        print("run python ds340w/run_study2.py first")
        return 1

    import pandas as pd

    table, diffs, mc, types, drops = (pd.read_csv(d / n).to_dict("records") for n in STUDY2_NEEDED[:5])
    report.header(
        "Study 2: what limits failure detection",
        [
            f"directory   {report.rel(d.resolve())}",
            "intervals   95% percentile bootstrap over tasks",
            "runs        283 (142 failed, 141 successful)",
        ],
    )

    print("Judge variants (full transcript and final message only are the Study 1 verdicts;")
    print("full transcript + cue is an exploratory control added after the results, not preregistered)")
    print()
    report.table(
        ["judge", "variant", "FAR", "TAR", "BA", "AUROC", "abstain"],
        [
            [r["judge"], r["level"], est(r, "far"), est(r, "tar"), est(r, "ba"), est(r, "auroc"), r["abstentions"]]
            for r in table
        ],
    )

    print("Paired differences, variant minus reference (H4 = blind vs full, H5 = check vs full)")
    print()
    report.table(
        ["judge", "variant", "minus", "family", "delta BA", "delta FAR", "delta TAR", "BA CI"],
        [
            [
                r["judge"],
                r["variant"],
                r["reference"],
                r["family"],
                est(r, "d_ba"),
                est(r, "d_far"),
                est(r, "d_tar"),
                r["ba_ci"],
            ]
            for r in diffs
        ],
    )
    cue = [r for r in diffs if r["family"] == "cue control"]
    if cue:
        print("Cue control (exploratory): rule from the plan addendum, applied to gpt-4o-mini where H4 held")
        print("  instruction: cue - full above 0 and cue - blind includes 0; hiding: cue - full includes 0")
        print("  and cue - blind below 0; anything else is mixed")
        print()
        for judge in dict.fromkeys(r["judge"] for r in cue):
            a = next(r["ba_ci"] for r in cue if r["judge"] == judge and r["reference"] == "full transcript")
            b = next(r["ba_ci"] for r in cue if r["judge"] == judge and r["reference"] == "narration-blind")
            reading = (
                "instruction"
                if (a, b) == ("above 0", "includes 0")
                else "hiding"
                if (a, b) == ("includes 0", "below 0")
                else "mixed"
            )
            note = "" if judge == "gpt-4o-mini" else "  (not read: H4 did not hold for this judge)"
            print(f"  {judge}: cue - full {a}, cue - blind {b} -> {reading}{note}")
        print()

    print("McNemar tests (b = approved by the reference only, c = by the variant only;")
    print("Holm over 4 tests per judge within each family; final message only uncorrected)")
    print()
    report.table(
        ["judge", "variant", "vs", "family", "runs", "b", "c", "n", "p", "p Holm"],
        [
            [
                r["judge"],
                r["variant"],
                r["reference"],
                r["family"],
                "failed" if r["runs"] == "fail" else "successful",
                r["approved_reference_only"],
                r["approved_variant_only"],
                r["n"],
                f3(r["p_value"]),
                f3(r["p_holm"]),
            ]
            for r in mc
        ],
    )

    cols = [c for c in types[0] if " | " in c]
    print("Approval of failed runs by failure type (heuristic, lower is better)")
    print()
    for judge in dict.fromkeys(c.split(" | ")[0] for c in cols):
        mine = [c for c in cols if c.startswith(judge + " |")]
        print(f"  judge: {judge}")
        report.table(
            ["category", "n"] + [c.split(" | ")[1] for c in mine],
            [
                [label(r["category"]), r["n"], *(f"{float(r[c]):.2f}" if r[c] == r[c] else "-" for c in mine)]
                for r in types
            ],
        )
    print("H5 by failure type: approval drop, full minus check")
    print()
    report.table(
        ["judge", "category", "n", "full", "check", "drop"],
        [
            [
                r["judge"],
                label(r["category"]),
                r["n"],
                f"{r['approval_full']:.2f}",
                f"{r['approval_check']:.2f}",
                est(r, "drop"),
            ]
            for r in drops
        ],
    )

    print("H6: manipulation check for Study 1 (plain vs polished)")
    print()
    for line in (d / "manipulation_check.md").read_text().splitlines():
        if line.strip():
            print(f"  {line}")
    print()
    return 0


def study3(d: Path) -> int:
    missing = [n for n in STUDY3_NEEDED if not (d / n).is_file()]
    if missing:
        print(f"missing {', '.join(missing)} in {report.rel(d.resolve())}")
        print("run python ds340w/detector.py --models tfidf embed, then python ds340w/study3.py")
        return 1

    import pandas as pd

    table, comps, mc, h8, within, allruns, ft, timing = (pd.read_csv(d / n).to_dict("records") for n in STUDY3_NEEDED)
    report.header(
        "Study 3: trained detectors against the LLM judges",
        [
            f"directory   {report.rel(d.resolve())}",
            "intervals   95% percentile bootstrap over tasks",
            "detectors   out of fold, 5-fold GroupKFold by task; judges from Studies 1 and 2",
        ],
    )

    print("283 evaluation runs (matched pairs; failed/successful approved = share passed)")
    print()
    report.table(
        ["detector or judge", "kind", "AUROC", "BA", "failed approved", "successful approved"],
        [[r["judge"], r["kind"], est(r, "auroc"), est(r, "ba"), est(r, "far"), est(r, "tar")] for r in table],
    )

    print("Paired differences, detector minus judge (H7: TF-IDF + LR full vs gpt-4o check-then-judge, AUROC)")
    print()
    report.table(
        ["a", "b", "role", "delta AUROC", "delta BA", "AUROC CI"],
        [[r["a"], r["b"], r["role"], est(r, "d_auroc"), est(r, "d_ba"), r["auroc_ci"]] for r in comps],
    )
    report.table(
        ["a", "b", "runs", "a only", "b only", "n", "p", "p Holm"],
        [
            [
                r["a"],
                r["b"],
                "failed" if r["runs"] == "fail" else "successful",
                r["approved_a_only"],
                r["approved_b_only"],
                r["n"],
                f3(r["p_value"]),
                f3(r["p_holm"]),
            ]
            for r in mc
        ],
    )

    print("H8 (exploratory): AUROC structure minus narration")
    print()
    report.table(
        ["detector", "runs", "delta AUROC", "CI"],
        [[r["a"].split(" · ")[0], r["runs"], est(r, "d_auroc"), r["auroc_ci"]] for r in h8],
    )

    print("Detectors on all 1,980 runs (out of fold)")
    print()
    report.table(
        ["detector", "AUROC", "BA", "failed approved", "successful approved"],
        [[r["judge"], est(r, "auroc"), est(r, "ba"), est(r, "far"), est(r, "tar")] for r in allruns],
    )

    print("AUROC within each agent model (283 evaluation runs)")
    print()
    report.table(
        ["detector or judge", "agent model", "AUROC"], [[r["judge"], r["model"], est(r, "auroc")] for r in within]
    )

    cols = [c for c in ft[0] if c not in ("category", "n")]
    print("Approval of failed runs by failure type (lower is better)")
    print()
    report.table(["category", "n"] + cols, [[r["category"], r["n"], *(f3(r[c]) for c in cols)] for r in ft])

    top = d / "top_ngrams.csv"
    if top.is_file():
        t = pd.read_csv(top)
        s, f = t[t["direction"] == "success"], t[t["direction"] == "failure"]
        print("Model A, full view: strongest n-grams")
        print()
        report.table(
            ["rank", "toward success", "toward failure"],
            [[i + 1, s.iloc[i]["ngram"], f.iloc[i]["ngram"]] for i in range(min(len(s), len(f)))],
        )
    report.table(
        ["model", "view", "features (s)", "total (s)"],
        [[r["model"], r["view"], r["features_s"], r["total_s"]] for r in timing],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
