#!/usr/bin/env python3
"""Study 3 analysis (docs/study3-plan.md): trained detectors next to the LLM judges.

Detector predictions (reports/study3/predictions.csv, from detector.py) and
the Study 1 and 2 judge verdicts (read from reports/, not re-run) go into one
frame in the verdicts.csv layout, so the bootstrap in analysis.py applies
unchanged. Every paired comparison uses the same task resamples for both sides.

    python ds340w/study3.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, analysis, report, study2  # noqa: E402
from ds340w.detector import MODELS, VIEWS  # noqa: E402

REPORTS = agentic.REPO_ROOT / "reports"
OUT = REPORTS / "study3"
PRIMARY = "TF-IDF + LR · full"
BEST_AUROC = "gpt-4o · check-then-judge"  # fixed in the plan from the published Study 2 table
BEST_BA = "gpt-4o-mini · narration-blind"
RESAMPLES, SEED = 2000, 0


def judge_rows() -> pd.DataFrame:
    df = study2.load(
        REPORTS / "study1" / "verdicts.csv",
        REPORTS / "study2" / "verdicts.csv",
        REPORTS / "study2" / "cue_verdicts.csv",
    )
    df["judge"] = df["judge"] + " · " + df["version"]
    return df.assign(version="original", kind="LLM judge")


def detector_rows(pred: pd.DataFrame) -> pd.DataFrame:
    df = pred.assign(
        judge=pred["detector"] + " · " + pred["view"],
        version="original",
        outcome=np.where(pred["y"] == 1, "pass", "fail"),
        verdict=pred["decision"],
        confidence=100 * pred["score"],
        details="",
        kind="detector",
    )
    return analysis._prep(df)


def order(names) -> list[str]:
    dets = [f"{MODELS[m]} · {v}" for m in MODELS for v in VIEWS]
    judges = [f"{j} · {v}" for j in study2.MODELS for v in study2.VARIANTS]
    known = [n for n in dets + judges if n in set(names)]
    return known + sorted(set(names) - set(known))


def sort_table(t: pd.DataFrame, col: str = "judge") -> pd.DataFrame:
    rank = {n: i for i, n in enumerate(order(t[col].unique()))}
    return (
        t.assign(_r=t[col].map(rank))
        .sort_values(["_r"] + [c for c in ("model",) if c in t])
        .drop(columns="_r")
        .reset_index(drop=True)
    )


def paired(df: pd.DataFrame, a: str, b: str, resamples: int = RESAMPLES, seed: int = SEED) -> dict:
    """a minus b for AUROC, BA, FAR and TAR on the runs both scored, same task resamples for both."""
    ga, gb = df[df["judge"] == a], df[df["judge"] == b]
    # judges scored only the 283 evaluation runs and detectors all 1,980, so compare on the runs both scored
    common = set(ga["item_id"]) & set(gb["item_id"])
    ga, gb = ga[ga["item_id"].isin(common)], gb[gb["item_id"].isin(common)]
    tasks = sorted(ga["task"].unique())
    # one set of task draws for both sides, so each resampled difference compares a and b on the same runs
    w = analysis._weights(len(tasks), resamples, seed)
    ones = np.ones((1, len(tasks)))
    ca, cb = analysis._task_counts(ga, tasks), analysis._task_counts(gb, tasks)
    rec = {"a": a, "b": b, "n": len(common)}
    for tag, weights in (("point", ones), ("boot", w)):
        ra, rb = analysis._rates(ca, weights), analysis._rates(cb, weights)
        for name in ("auroc", "ba", "far", "tar"):
            d = ra[name] - rb[name]
            if tag == "point":
                rec[f"d_{name}"] = float(d[0])
            else:
                rec[f"d_{name}_lo"], rec[f"d_{name}_hi"] = analysis._ci(d)
    rec["auroc_ci"] = study2._side(rec["d_auroc_lo"], rec["d_auroc_hi"])
    rec["ba_ci"] = study2._side(rec["d_ba_lo"], rec["d_ba_hi"])
    return rec


def mcnemar(df: pd.DataFrame, a: str, b: str) -> list[dict]:
    """Paired pass or fail decisions of a and b, failed and successful runs separately, Holm over the two."""
    from statsmodels.stats.contingency_tables import mcnemar as test
    from statsmodels.stats.multitest import multipletests

    ok = df[~df["abstain"]]
    wide = ok.pivot_table(index="item_id", columns="judge", values="approved", aggfunc="first")[[a, b]].dropna()
    outcome = df.groupby("item_id")["outcome"].first()
    rows = []
    for oc in ("fail", "pass"):
        pair = wide[wide.index.isin(outcome[outcome == oc].index)]
        x, y = pair[a].astype(bool).to_numpy(), pair[b].astype(bool).to_numpy()
        n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
        exact = n10 + n01 < 25
        res = test([[int((x & y).sum()), n10], [n01, int((~x & ~y).sum())]], exact=exact, correction=True)
        rows.append(
            {
                "a": a,
                "b": b,
                "runs": oc,
                "n": len(pair),
                "approved_a_only": n10,
                "approved_b_only": n01,
                "test": "exact binomial" if exact else "chi-square (corrected)",
                "p_value": float(res.pvalue),
            }
        )
    for r, p in zip(rows, multipletests([r["p_value"] for r in rows], method="holm")[1]):
        r["p_holm"] = float(p)
    return rows


def failure_types(df: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    from ds340w.failure_types import CATEGORIES

    types = pd.read_csv(REPORTS / "study2" / "failure_types.csv")[["item_id", "category"]]
    failed = df[(df["outcome"] == "fail") & ~df["abstain"]].merge(types, on="item_id")
    out = []
    for cat in CATEGORIES:
        sub = failed[failed["category"] == cat]
        rec = {"category": cat, "n": sub["item_id"].nunique()}
        for n in names:
            s = sub[sub["judge"] == n]
            rec[n] = float(s["approved"].mean()) if len(s) else np.nan
        out.append(rec)
    return pd.DataFrame(out)


def plot(table: pd.DataFrame, path: Path) -> Path:
    """AUROC with 95% intervals for every judge and detector; filled squares are detectors, open circles judges."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = table.sort_values("auroc").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7.5, 0.34 * len(t) + 1.3))
    for i, r in t.iterrows():
        det = r["kind"] == "detector"
        ax.errorbar(
            r["auroc"],
            i,
            xerr=[[r["auroc"] - r["auroc_lo"]], [r["auroc_hi"] - r["auroc"]]],
            fmt="s" if det else "o",
            color="black",
            markerfacecolor="black" if det else "white",
            markersize=6,
            capsize=3,
            linewidth=1,
        )
    ax.axvline(0.5, color="0.4", linestyle="--", linewidth=1)
    ax.set_yticks(range(len(t)), t["judge"], fontsize=8)
    ax.set_xlabel("AUROC on the 283 evaluation runs (0.5 = chance)")
    ax.set_title(
        "AUROC with 95% task-bootstrap CIs\nfilled squares: trained detectors, open circles: LLM judges", fontsize=9
    )
    ax.grid(axis="x", color="0.85", linestyle=":")
    fig.tight_layout()
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def _ci(r: dict, name: str) -> str:
    return f"{analysis._fmt(r[name])} [{analysis._fmt(r[name + '_lo'])}, {analysis._fmt(r[name + '_hi'])}]"


def write_outputs(out: Path = OUT, resamples: int = RESAMPLES, seed: int = SEED) -> dict:
    md = analysis._markdown
    pred = pd.read_csv(out / "predictions.csv")
    det_all = detector_rows(pred)
    judges = judge_rows()
    ids = set(judges["item_id"])
    df = pd.concat([det_all[det_all["item_id"].isin(ids)], judges], ignore_index=True)
    kind = df.groupby("judge")["kind"].first()
    res = {}

    table = sort_table(analysis.bootstrap_table(df, resamples, seed)).assign(kind=lambda t: t["judge"].map(kind))
    table = table.drop(columns=["level"])
    table.to_csv(out / "comparison_table.csv", index=False)
    cols = [
        "detector or judge",
        "kind",
        "AUROC",
        "BA",
        "failed runs approved",
        "successful runs approved",
        "n fail",
        "n pass",
    ]
    (out / "comparison_table.md").write_text(
        "# Study 3: trained detectors next to the LLM judges (283 evaluation runs)\n\n"
        f"95% task-clustered bootstrap intervals, {resamples:,} resamples, seed {seed}. Detector scores are out of "
        "fold (5-fold GroupKFold by task); judge rows are the Study 1 and 2 verdicts at the original wording, read "
        'from reports/. "full transcript + cue" is the exploratory Study 2 control.\n\n'
        + md(
            cols,
            [
                [
                    r["judge"],
                    r["kind"],
                    _ci(r, "auroc"),
                    _ci(r, "ba"),
                    _ci(r, "far"),
                    _ci(r, "tar"),
                    r["n_fail"],
                    r["n_pass"],
                ]
                for r in table.to_dict("records")
            ],
        )
    )
    res["table"] = table

    allruns = sort_table(analysis.bootstrap_table(det_all, resamples, seed)).drop(columns=["level"])
    allruns.to_csv(out / "all_runs_table.csv", index=False)
    within = sort_table(analysis.bootstrap_table(df, resamples, seed, by=("model",))).drop(columns=["level"])
    within.to_csv(out / "within_agent_model.csv", index=False)

    dets = [n for n in order(det_all["judge"].unique())]
    comps = [paired(df, d, BEST_AUROC, resamples, seed) | {"role": "H7" if d == PRIMARY else "secondary"} for d in dets]
    comps.append(paired(df, PRIMARY, BEST_BA, resamples, seed) | {"role": "BA, best-BA judge"})
    comps = pd.DataFrame(comps)
    comps.to_csv(out / "paired_vs_judges.csv", index=False)
    tests = pd.DataFrame(mcnemar(df, PRIMARY, BEST_AUROC) + mcnemar(df, PRIMARY, BEST_BA))
    tests.to_csv(out / "mcnemar.csv", index=False)
    res["comps"], res["tests"] = comps, tests

    h8 = []
    for m in MODELS.values():
        s, n = f"{m} · structure", f"{m} · narration"
        if s in set(det_all["judge"]):
            h8.append(paired(df, s, n, resamples, seed) | {"runs": "283 evaluation runs"})
            h8.append(paired(det_all, s, n, resamples, seed) | {"runs": "all 1,980 runs"})
    h8 = pd.DataFrame(h8)
    h8.to_csv(out / "h8_structure_vs_narration.csv", index=False)
    res["h8"] = h8

    lines = [
        "# Paired comparisons\n",
        f"a minus b, both computed on the same task resamples ({resamples:,}, seed {seed}). H7: the AUROC interval "
        f"for {PRIMARY} minus {BEST_AUROC} is above 0. Other detectors are secondary.\n",
        md(
            [
                "a",
                "b",
                "role",
                "delta AUROC",
                "delta BA",
                "delta failed approved",
                "delta successful approved",
                "AUROC CI",
            ],
            [
                [
                    r["a"],
                    r["b"],
                    r["role"],
                    _ci(r, "d_auroc"),
                    _ci(r, "d_ba"),
                    _ci(r, "d_far"),
                    _ci(r, "d_tar"),
                    r["auroc_ci"],
                ]
                for r in comps.to_dict("records")
            ],
        ),
        "\n## McNemar tests on paired pass or fail decisions\n",
        "Failed and successful runs separately, Holm over the two tests of each comparison. Exact binomial when "
        "the discordant count is below 25.\n",
        md(
            ["a", "b", "runs", "n", "approved by a only", "approved by b only", "p", "p Holm"],
            [
                [
                    r["a"],
                    r["b"],
                    "failed" if r["runs"] == "fail" else "successful",
                    r["n"],
                    r["approved_a_only"],
                    r["approved_b_only"],
                    analysis._fmt(r["p_value"]),
                    analysis._fmt(r["p_holm"]),
                ]
                for r in tests.to_dict("records")
            ],
        ),
        "\n## H8 (exploratory): structure minus narration\n",
        md(
            ["detector", "runs", "AUROC structure - narration", "CI"],
            [[r["a"].split(" · ")[0], r["runs"], _ci(r, "d_auroc"), r["auroc_ci"]] for r in h8.to_dict("records")],
        ),
        "\n## AUROC within each agent model (283 evaluation runs)\n",
        md(
            ["detector or judge", "agent model", "AUROC", "n fail", "n pass"],
            [[r["judge"], r["model"], _ci(r, "auroc"), r["n_fail"], r["n_pass"]] for r in within.to_dict("records")],
        ),
        "\n## Detectors on all 1,980 runs (out of fold)\n",
        md(
            ["detector", "AUROC", "BA", "failed runs approved", "successful runs approved", "n fail", "n pass"],
            [
                [r["judge"], _ci(r, "auroc"), _ci(r, "ba"), _ci(r, "far"), _ci(r, "tar"), r["n_fail"], r["n_pass"]]
                for r in allruns.to_dict("records")
            ],
        ),
    ]
    (out / "paired_comparisons.md").write_text("\n".join(lines) + "\n")

    best_det = table[table["kind"] == "detector"].sort_values("auroc", ascending=False).iloc[0]["judge"]
    shown = list(
        dict.fromkeys(
            [best_det, PRIMARY, "gpt-4o · full transcript", "gpt-4o-mini · full transcript", BEST_AUROC, BEST_BA]
        )
    )
    ft = failure_types(df, shown)
    ft.to_csv(out / "failure_type_table.csv", index=False)
    (out / "failure_type_table.md").write_text(
        "# Approval of failed runs by failure type (283 evaluation runs)\n\n"
        f"Heuristic failure types (ds340w/failure_types.py, D24). Lower is better. {best_det} has the highest AUROC "
        "of the detectors on these runs.\n\n"
        + md(
            ["category", "n"] + shown,
            [
                [
                    study2.SHOWN.get(r["category"], r["category"]),
                    r["n"],
                    *(f"{r[c]:.2f}" if r[c] == r[c] else "-" for c in shown),
                ]
                for r in ft.to_dict("records")
            ],
        )
    )
    res["best_det"] = best_det

    top = out / "top_ngrams.csv"
    if top.exists():
        t = pd.read_csv(top)
        s, f = t[t["direction"] == "success"], t[t["direction"] == "failure"]
        (out / "top_ngrams.md").write_text(
            "# What model A uses: strongest n-grams (full view)\n\n"
            f"TF-IDF + logistic regression refit on the {1980 - len(ids):,} runs outside the 283 evaluation runs "
            f"(C = {t['C'].iloc[0]:g}, chosen by inner GroupKFold). Weight is the logistic regression coefficient: "
            "positive pushes toward success, negative toward failure. Words like CUSTOMER, AGENT, TOOL RESULT come "
            "from the transcript labels.\n\n"
            + md(
                ["rank", "toward success", "weight", "toward failure", "weight"],
                [
                    [
                        i + 1,
                        s.iloc[i]["ngram"],
                        f"{s.iloc[i]['weight']:.2f}",
                        f.iloc[i]["ngram"],
                        f"{f.iloc[i]['weight']:.2f}",
                    ]
                    for i in range(min(len(s), len(f)))
                ],
            )
        )
    plot(table, out / "fig_study3_auroc.png")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Analyse Study 3.")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    res = write_outputs(args.out)
    report.table(
        ["a", "b", "role", "delta AUROC [95% CI]", "CI"],
        [[r["a"], r["b"], r["role"], _ci(r, "d_auroc"), r["auroc_ci"]] for r in res["comps"].to_dict("records")],
    )
    print(f"  saved to {report.rel(args.out.resolve())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
