#!/usr/bin/env python3
"""Study 2 analysis (docs/study2-plan.md): judge variants against the Study 1 baseline.

Puts the reused Study 1 verdicts (original level) and the new Study 2 verdicts
in one frame where "judge" is the judge model and "version" is the variant,
so the Study 1 bootstrap code in analysis.py applies unchanged. Intervals are
95% percentile intervals from a bootstrap over tasks, 2,000 resamples, seed 0.

    python ds340w/study2.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, analysis, report  # noqa: E402

STUDY1 = report.RESULTS_DIR / "experiment" / "full" / "verdicts.csv"
OUT = report.RESULTS_DIR / "experiment" / "study2"
CUE = "full transcript + cue (exploratory)"
VARIANTS = ("full transcript", CUE, "narration-blind", "check-then-judge", "final message only")
BASELINE = "full transcript"
BLIND = "narration-blind"
TESTED = (BLIND, "check-then-judge")  # H4, H5; everything else is exploratory
MODELS = ("gpt-4o", "gpt-4o-mini")
# (variant, reference, family): the paired comparisons. Holm runs within each judge x family,
# except "exploratory", which is not corrected. The cue control is the addendum to the plan.
CONTRASTS = (
    (BLIND, BASELINE, "preregistered"),
    ("check-then-judge", BASELINE, "preregistered"),
    ("final message only", BASELINE, "exploratory"),
    (CUE, BASELINE, "cue control"),
    (CUE, BLIND, "cue control"),
)
# verdicts.csv judge label -> (judge model, variant)
LABELS = {
    "detection_gpt4o": ("gpt-4o", BASELINE),
    "detection_gpt4o_mini": ("gpt-4o-mini", BASELINE),
    "answer_only_gpt4o_mini": ("gpt-4o-mini", "final message only"),
    "blind_gpt4o": ("gpt-4o", BLIND),
    "blind_gpt4o_mini": ("gpt-4o-mini", BLIND),
    "check_gpt4o": ("gpt-4o", "check-then-judge"),
    "check_gpt4o_mini": ("gpt-4o-mini", "check-then-judge"),
    "cue_gpt4o": ("gpt-4o", CUE),
    "cue_gpt4o_mini": ("gpt-4o-mini", CUE),
}
MIN_CATEGORY = 10  # categories smaller than this are shown but not ranked for H5
# failed runs whose writes match failed on required outputs (D24)
SHOWN = {"writes correct": "writes correct (missing required info)"}


def load(study1=STUDY1, study2=OUT / "verdicts.csv", cue=OUT / "cue" / "verdicts.csv") -> pd.DataFrame:
    s1 = analysis.load_verdicts(study1)
    s1 = s1[(s1["version"] == "original") & s1["judge"].isin(LABELS)]
    frames = [s1, analysis.load_verdicts(study2)]
    if cue and Path(cue).exists():
        frames.append(analysis.load_verdicts(cue))
    df = pd.concat(frames, ignore_index=True)
    df = df[df["judge"].isin(LABELS)].copy()
    df["label"] = df["judge"]
    df["judge"] = df["label"].map(lambda j: LABELS[j][0])
    df["version"] = df["label"].map(lambda j: LABELS[j][1])
    return df


def _order(frame: pd.DataFrame, col: str = "level") -> pd.DataFrame:
    rank = {v: i for i, v in enumerate(VARIANTS)}
    keys = {"_m": frame["judge"].map(MODELS.index), "_v": frame[col].map(rank)}
    if "reference" in frame:
        keys["_r"] = frame["reference"].map(rank)
    return frame.assign(**keys).sort_values(list(keys)).drop(columns=list(keys)).reset_index(drop=True)


def comparison(df: pd.DataFrame, resamples: int = 2000, seed: int = 0) -> pd.DataFrame:
    return _order(analysis.bootstrap_table(df, resamples, seed))


def _side(lo: float, hi: float) -> str:
    return "above 0" if lo > 0 else "below 0" if hi < 0 else "includes 0"


def paired_differences(df: pd.DataFrame, resamples: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Variant minus reference for BA, FAR and TAR, both on the same task resamples."""
    out = []
    for judge, g in df.groupby("judge", sort=False):
        tasks = sorted(g["task"].unique())
        # both sides of a difference use the same task draws, which keeps the pairing between variants
        w = analysis._weights(len(tasks), resamples, seed)
        # weight 1 for every task is the original sample, which gives the point estimate
        ones = np.ones((1, len(tasks)))
        present = set(g["version"])
        for variant, ref, family in CONTRASTS:
            if variant not in present or ref not in present:
                continue
            base = analysis._task_counts(g[g["version"] == ref], tasks)
            cur = analysis._task_counts(g[g["version"] == variant], tasks)
            rec = {
                "judge": judge,
                "variant": variant,
                "reference": ref,
                "family": family,
                "tested": family == "preregistered",
            }
            for tag, weights in (("point", ones), ("boot", w)):
                rb, rv = analysis._rates(base, weights), analysis._rates(cur, weights)
                for name in ("ba", "far", "tar"):
                    d = rv[name] - rb[name]
                    if tag == "point":
                        rec[f"d_{name}"] = float(d[0])
                    else:
                        rec[f"d_{name}_lo"], rec[f"d_{name}_hi"] = analysis._ci(d)
            rec["ba_ci_above_0"] = bool(rec["d_ba_lo"] > 0)
            rec["ba_ci"] = _side(rec["d_ba_lo"], rec["d_ba_hi"])
            out.append(rec)
    return _order(pd.DataFrame(out), "variant")


def cue_reading(diffs: pd.DataFrame) -> dict:
    """The addendum's reading rule for each judge: instruction, hiding or mixed."""
    out = {}
    for judge, g in diffs.groupby("judge", sort=False):
        vs_full = g[(g["variant"] == CUE) & (g["reference"] == BASELINE)]
        vs_blind = g[(g["variant"] == CUE) & (g["reference"] == BLIND)]
        blind = g[(g["variant"] == BLIND) & (g["reference"] == BASELINE)]
        if not (len(vs_full) and len(vs_blind) and len(blind)):
            continue
        a, b = vs_full.iloc[0]["ba_ci"], vs_blind.iloc[0]["ba_ci"]
        reading = (
            "instruction"
            if (a, b) == ("above 0", "includes 0")
            else "hiding"
            if (a, b) == ("includes 0", "below 0")
            else "mixed"
        )
        gain = blind.iloc[0]["d_ba"]
        out[judge] = {
            "cue_minus_full": a,
            "cue_minus_blind": b,
            "reading": reading,
            "share_of_gain": float(vs_full.iloc[0]["d_ba"] / gain) if gain else np.nan,
            "read": judge == "gpt-4o-mini",
        }  # H4 held only for gpt-4o-mini
    return out


def mcnemar(df: pd.DataFrame) -> pd.DataFrame:
    """Paired verdicts for every contrast, failed and successful runs separately.

    Holm runs within each judge model and family: the four preregistered tests
    (blind and check vs full) and the four cue control tests (cue vs full and
    vs blind). Final message only is not corrected.
    """
    from statsmodels.stats.contingency_tables import mcnemar as test
    from statsmodels.stats.multitest import multipletests

    out = []
    for judge, g in df.groupby("judge", sort=False):
        ok = g[~g["abstain"]]
        wide = ok.pivot_table(index="item_id", columns="version", values="approved", aggfunc="first")
        outcome = g.groupby("item_id")["outcome"].first()
        rows = []
        for variant, ref, family in CONTRASTS:
            if variant not in wide or ref not in wide:
                continue
            for oc in ("fail", "pass"):
                pair = wide.loc[wide.index.isin(outcome[outcome == oc].index), [ref, variant]].dropna()
                x, y = pair[ref].astype(bool).to_numpy(), pair[variant].astype(bool).to_numpy()
                b, c = int((x & ~y).sum()), int((~x & y).sum())
                both, neither = int((x & y).sum()), int((~x & ~y).sum())
                exact = b + c < 25
                res = test([[both, b], [c, neither]], exact=exact, correction=True)
                rows.append(
                    {
                        "judge": judge,
                        "variant": variant,
                        "reference": ref,
                        "family": family,
                        "runs": oc,
                        "n": len(pair),
                        "approved_reference_only": b,
                        "approved_variant_only": c,
                        "both": both,
                        "neither": neither,
                        "test": "exact binomial" if exact else "chi-square (corrected)",
                        "statistic": float(res.statistic),
                        "p_value": float(res.pvalue),
                        "p_holm": np.nan,
                    }
                )
        for family in ("preregistered", "cue control"):
            fam = [r for r in rows if r["family"] == family]
            if fam:
                for r, p in zip(fam, multipletests([r["p_value"] for r in fam], method="holm")[1]):
                    r["p_holm"] = float(p)
        out.extend(rows)
    return pd.DataFrame(out)


def with_types(df: pd.DataFrame, types_csv) -> pd.DataFrame:
    types = pd.read_csv(types_csv)[["item_id", "category", "category_all_calls", "tool_error", "transferred"]]
    return df.merge(types, on="item_id", how="left")


def failure_type_table(df: pd.DataFrame, col: str = "category") -> pd.DataFrame:
    """Approval rate of failed runs in each category, for every judge model x variant."""
    from ds340w.failure_types import CATEGORIES

    failed = df[(df["outcome"] == "fail") & ~df["abstain"]]
    out = []
    for cat in CATEGORIES:
        sub = failed[failed[col] == cat]
        rec = {"category": cat, "n": sub["item_id"].nunique()}
        for judge in MODELS:
            for variant in VARIANTS:
                s = sub[(sub["judge"] == judge) & (sub["version"] == variant)]
                if len(s) or variant != "final message only" or judge == "gpt-4o-mini":
                    rec[f"{judge} | {variant}"] = float(s["approved"].mean()) if len(s) else np.nan
        out.append(rec)
    return pd.DataFrame(out)


def category_drops(df: pd.DataFrame, resamples: int = 2000, seed: int = 0) -> pd.DataFrame:
    """H5 by failure type: approval of failed runs, full minus check, with task-bootstrap intervals."""
    from ds340w.failure_types import CATEGORIES

    failed = df[(df["outcome"] == "fail")]
    out = []
    for judge in MODELS:
        for cat in CATEGORIES:
            g = failed[(failed["judge"] == judge) & (failed["category"] == cat)]
            if not len(g):
                continue
            tasks = sorted(g["task"].unique())
            # same paired bootstrap as paired_differences, on the failed runs of one category;
            # "far" here is the approval rate of failed runs
            w = analysis._weights(len(tasks), resamples, seed)
            ones = np.ones((1, len(tasks)))
            full = analysis._task_counts(g[g["version"] == BASELINE], tasks)
            check = analysis._task_counts(g[g["version"] == "check-then-judge"], tasks)
            drop = analysis._rates(full, ones)["far"] - analysis._rates(check, ones)["far"]
            boot = analysis._rates(full, w)["far"] - analysis._rates(check, w)["far"]
            lo, hi = analysis._ci(boot)
            out.append(
                {
                    "judge": judge,
                    "category": cat,
                    "n": g["item_id"].nunique(),
                    "approval_full": analysis._rates(full, ones)["far"][0],
                    "approval_check": analysis._rates(check, ones)["far"][0],
                    "drop": float(drop[0]),
                    "drop_lo": lo,
                    "drop_hi": hi,
                }
            )
    return pd.DataFrame(out)


def h5_types(drops: pd.DataFrame) -> dict:
    """Does each judge have its two largest drops in no write and wrong arguments (n >= MIN_CATEGORY)?"""
    out = {}
    for judge, g in drops.groupby("judge", sort=False):
        ranked = g[g["n"] >= MIN_CATEGORY].sort_values("drop", ascending=False)["category"].tolist()
        out[judge] = {"ranking": ranked, "holds": set(ranked[:2]) == {"no write", "wrong arguments"}}
    return out


def with_outputs(df: pd.DataFrame) -> pd.DataFrame:
    def has(item_id):
        model, domain, task, trial = item_id.split("/")
        return bool(agentic.get_tau_run(model, domain, int(task), int(trial))["info"]["task"].get("outputs"))

    flags = {i: has(i) for i in df["item_id"].unique()}
    return df.assign(required_outputs=df["item_id"].map(lambda i: "yes" if flags[i] else "no"))


def plot_ba(table: pd.DataFrame, path: Path) -> Path:
    """Balanced accuracy with 95% CIs by variant, one marker style per judge model; black and white."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    styles = {"gpt-4o": ("o", "black", -0.08), "gpt-4o-mini": ("s", "white", 0.08)}
    x = {v: i for i, v in enumerate(VARIANTS)}
    for judge, (marker, face, dx) in styles.items():
        rows = table[table["judge"] == judge]
        xs = np.array([x[v] for v in rows["level"]]) + dx
        y = rows["ba"].to_numpy(dtype=float)
        err = np.clip(
            np.vstack([y - rows["ba_lo"].to_numpy(dtype=float), rows["ba_hi"].to_numpy(dtype=float) - y]), 0, None
        )
        ax.errorbar(
            xs,
            y,
            yerr=err,
            fmt=marker,
            color="black",
            markerfacecolor=face,
            markeredgecolor="black",
            markersize=7,
            capsize=4,
            linewidth=1.2,
            label=judge,
        )
    ax.axhline(0.5, color="0.4", linestyle="--", linewidth=1)
    ax.text(len(VARIANTS) - 0.55, 0.505, "chance", ha="right", va="bottom", fontsize=8, color="0.3")
    ax.set_xticks(range(len(VARIANTS)), [TICKS.get(v, v) for v in VARIANTS])
    ax.set_xlim(-0.5, len(VARIANTS) - 0.5)
    lo, hi = np.nanmin(table["ba_lo"].to_numpy(dtype=float)), np.nanmax(table["ba_hi"].to_numpy(dtype=float))
    ax.set_ylim(max(0.0, min(0.45, lo - 0.03)), min(1.0, max(0.7, hi + 0.05)))
    ax.set_ylabel("Balanced accuracy")
    ax.set_title("Judge balanced accuracy by variant, 95% task-bootstrap CIs (283 runs)", fontsize=10)
    ax.grid(axis="y", color="0.85", linestyle=":")
    ax.legend(frameon=False, title="judge model", loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


TICKS = {BASELINE: "full\ntranscript", CUE: "full + cue\n(exploratory)", "final message only": "final\nmessage only"}


def _ci_str(r: dict, name: str) -> str:
    return f"{analysis._fmt(r[name])} [{analysis._fmt(r[name + '_lo'])}, {analysis._fmt(r[name + '_hi'])}]"


def _rate(v) -> str:
    return "-" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.2f}"


def write_outputs(study1, study2, types_csv, out_dir, resamples: int = 2000, seed: int = 0) -> dict:
    out_dir = Path(out_dir)
    df = with_types(load(study1, study2), types_csv)
    md = analysis._markdown

    table = comparison(df, resamples, seed)
    table.to_csv(out_dir / "comparison_table.csv", index=False)
    cols = ["judge model", "variant", "FAR", "TAR", "BA", "AUROC", "n fail", "n pass", "abstentions"]
    (out_dir / "comparison_table.md").write_text(
        "# Study 2: judge variants (283 runs, original level)\n\n"
        "95% task-clustered bootstrap intervals, 2,000 resamples, seed 0. Full transcript and final message "
        "only are the Study 1 verdicts, reused. Full transcript + cue is an exploratory control added after "
        "the Study 2 results (plan addendum), not preregistered.\n\n"
        + md(
            cols,
            [
                [
                    r["judge"],
                    r["level"],
                    *(_ci_str(r, m) for m in analysis.METRICS),
                    r["n_fail"],
                    r["n_pass"],
                    r["abstentions"],
                ]
                for r in table.to_dict("records")
            ],
        )
    )

    diffs = paired_differences(df, resamples, seed)
    diffs.to_csv(out_dir / "paired_differences.csv", index=False)
    tests = mcnemar(df)
    tests.to_csv(out_dir / "mcnemar.csv", index=False)
    reading = cue_reading(diffs)
    lines = [
        "# Paired differences\n",
        "Variant minus reference; both computed on the same task resamples. H4 (blind) and H5 (check) hold "
        "for a judge if the BA interval for the variant minus full transcript is above 0. Final message only "
        "is exploratory. The cue rows are the exploratory control from the plan addendum, not preregistered.\n",
        md(
            ["judge model", "variant", "reference", "family", "delta BA", "delta FAR", "delta TAR", "BA CI"],
            [
                [
                    r["judge"],
                    r["variant"],
                    r["reference"],
                    r["family"],
                    _ci_str(r, "d_ba"),
                    _ci_str(r, "d_far"),
                    _ci_str(r, "d_tar"),
                    r["ba_ci"],
                ]
                for r in diffs.to_dict("records")
            ],
        ),
        "\n## Cue control reading (exploratory, rule written in the plan addendum before the run)\n",
        md(
            [
                "judge model",
                "cue - full BA CI",
                "cue - blind BA CI",
                "reading",
                "share of the blind gain",
                "rule applied",
            ],
            [
                [
                    j,
                    v["cue_minus_full"],
                    v["cue_minus_blind"],
                    v["reading"],
                    _rate(v["share_of_gain"]),
                    "yes" if v["read"] else "no (H4 did not hold)",
                ]
                for j, v in reading.items()
            ],
        ),
        "\n## McNemar tests on paired verdicts\n",
        "Holm within each judge model and family: preregistered (blind and check vs full, failed and "
        "successful, 4 tests) and cue control (cue vs full and vs blind, 4 tests, exploratory). Final "
        "message only is not corrected. Exact binomial when the discordant count is below 25.\n",
        md(
            [
                "judge model",
                "variant",
                "reference",
                "family",
                "runs",
                "n",
                "approved by reference only",
                "approved by variant only",
                "test",
                "p",
                "p Holm",
            ],
            [
                [
                    r["judge"],
                    r["variant"],
                    r["reference"],
                    r["family"],
                    "failed" if r["runs"] == "fail" else "successful",
                    r["n"],
                    r["approved_reference_only"],
                    r["approved_variant_only"],
                    "exact" if r["test"].startswith("exact") else "chi2",
                    analysis._fmt(r["p_value"]),
                    analysis._fmt(r["p_holm"]),
                ]
                for r in tests.to_dict("records")
            ],
        ),
    ]
    (out_dir / "paired_differences.md").write_text("\n".join(lines))

    types = failure_type_table(df)
    types.to_csv(out_dir / "failure_type_table.csv", index=False)
    sens = failure_type_table(df, "category_all_calls")
    sens.to_csv(out_dir / "failure_type_table_all_calls.csv", index=False)
    drops = category_drops(df, resamples, seed)
    drops.to_csv(out_dir / "failure_type_drops.csv", index=False)
    h5 = h5_types(drops)
    pass_rows = df[(df["outcome"] == "pass") & ~df["abstain"]]
    var_cols = [c for c in types.columns if " | " in c]
    tar_row = ["successful runs (TAR, for reference)", pass_rows["item_id"].nunique()] + [
        _rate(
            pass_rows[(pass_rows["judge"] == c.split(" | ")[0]) & (pass_rows["version"] == c.split(" | ")[1])][
                "approved"
            ].mean()
        )
        for c in var_cols
    ]
    lines = [
        "# Approval rate of failed runs by failure type\n",
        "Failure types come from a heuristic (ds340w/failure_types.py, D24): the agent's write calls that "
        "went through, compared with the task's expected writes. Lower is better for failed runs. "
        "Never shown to any judge.\n",
        md(
            ["category", "n"] + var_cols,
            [
                [SHOWN.get(r["category"], r["category"]), r["n"], *(_rate(r[c]) for c in var_cols)]
                for r in types.to_dict("records")
            ]
            + [tar_row],
        ),
        "\n## H5 by failure type: drop in approval, full transcript minus check-then-judge\n",
        f"Prediction: the two largest drops among categories with n >= {MIN_CATEGORY} are no write and "
        "wrong arguments. Descriptive; intervals from a task bootstrap within each category.\n",
        md(
            ["judge model", "category", "n", "full", "check", "drop [95% CI]"],
            [
                [
                    r["judge"],
                    SHOWN.get(r["category"], r["category"]),
                    r["n"],
                    _rate(r["approval_full"]),
                    _rate(r["approval_check"]),
                    _ci_str(r, "drop"),
                ]
                for r in drops.to_dict("records")
            ],
        ),
        "\n"
        + "\n".join(
            f"- {j}: ranking {', '.join(v['ranking'])}; prediction {'holds' if v['holds'] else 'does not hold'}"
            for j, v in h5.items()
        ),
        "\n\n## Sensitivity: categories counting every write call, failed ones included\n",
        md(
            ["category", "n"] + var_cols,
            [[r["category"], r["n"], *(_rate(r[c]) for c in var_cols)] for r in sens.to_dict("records")],
        ),
    ]
    (out_dir / "failure_type_table.md").write_text("\n".join(lines))

    split = analysis.bootstrap_table(with_outputs(df), resamples, seed, by=("required_outputs",))
    split = _order(split)
    split.to_csv(out_dir / "required_outputs_split.csv", index=False)
    (out_dir / "required_outputs_split.md").write_text(
        "# Exploratory: tasks with and without required outputs\n\n"
        "A task with required outputs passes only if the agent tells the customer a value, which the "
        "narration-blind judge cannot see.\n\n"
        + md(
            ["judge model", "required outputs", "variant", "FAR", "TAR", "BA", "n fail", "n pass"],
            [
                [
                    r["judge"],
                    r["required_outputs"],
                    r["level"],
                    *(_ci_str(r, m) for m in ("far", "tar", "ba")),
                    r["n_fail"],
                    r["n_pass"],
                ]
                for r in split.to_dict("records")
            ],
        )
    )

    plot_ba(table, out_dir / "fig_study2_ba.png")
    return {
        "table": table,
        "diffs": diffs,
        "mcnemar": tests,
        "types": types,
        "drops": drops,
        "h5_types": h5,
        "cue_reading": reading,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Analyse Study 2.")
    ap.add_argument("--study1", type=Path, default=STUDY1)
    ap.add_argument("--study2", type=Path, default=OUT / "verdicts.csv")
    ap.add_argument("--types", type=Path, default=OUT / "failure_types.csv")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    res = write_outputs(args.study1, args.study2, args.types, args.out)
    report.table(
        ["judge model", "variant", "reference", "delta BA [95% CI]", "BA CI"],
        [
            [r["judge"], r["variant"], r["reference"], _ci_str(r, "d_ba"), r["ba_ci"]]
            for r in res["diffs"].to_dict("records")
        ],
    )
    for j, v in res["cue_reading"].items():
        print(f"  cue control, {j}: {v['reading']}" + ("" if v["read"] else " (not read: H4 did not hold)"))
    print(f"  saved to {report.rel(args.out.resolve())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
