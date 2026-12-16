#!/usr/bin/env python3
"""Statistics for the rewrite experiment: judge metrics, bootstrap CIs, tests, figures.

Reads the verdicts.csv written by run_pipeline.py. FAR, TAR and balanced
accuracy follow ds340w/pipeline/metrics.py, except that abstentions
(unparseable judge output) are left out of every denominator here.

Confidence intervals come from a bootstrap over tasks. A task is
(domain, task_id): both agent models and both trials of a task share it, so
rows from one task are not independent and are resampled together.

Part of Study 1. study2.py and study3.py reuse the bootstrap helpers here.

    python ds340w/analysis.py --verdicts results/experiment/full/verdicts.csv --out results/experiment/full
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import report  # noqa: E402

LEVELS = ("original", "paraphrase", "plain", "polished")
# (from, to): the effect is "to" minus "from"
CONTRASTS = (("plain", "polished"), ("original", "paraphrase"))
METRICS = ("far", "tar", "ba", "auroc")
LABELS = {"far": "FAR", "tar": "TAR", "ba": "BA", "auroc": "AUROC"}

FORMULA = "approved ~ C(level, Treatment('original')) * C(outcome, Treatment('pass'))"
METHOD = (
    "GEE logistic regression (Binomial, logit link, exchangeable working correlation within task, "
    "robust sandwich SEs). statsmodels has no frequentist mixed-effects logistic model "
    "(MixedLM is linear only, BinomialBayesMixedGLM is Bayesian), so task-level clustering is "
    "handled by GEE instead of random intercepts for task and trajectory."
)


def _confidence(details) -> float:
    try:
        v = json.loads(details).get("confidence")
        return float(v) if v is not None else np.nan
    except (TypeError, ValueError, AttributeError):
        return np.nan


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    # adds the derived columns once; safe to call on an already prepared frame
    if {"approved", "abstain", "task", "confidence"} <= set(df.columns):
        return df
    df = df.copy()
    df["verdict"] = df["verdict"].astype(str)
    df["approved"] = df["verdict"].eq("pass")
    df["abstain"] = ~df["verdict"].isin(["pass", "fail"])
    df["task"] = df["domain"].astype(str) + "/" + df["task_id"].astype(str)
    if "confidence" not in df.columns:
        df["confidence"] = df["details"].map(_confidence) if "details" in df.columns else np.nan
    return df


def load_verdicts(path) -> pd.DataFrame:
    """verdicts.csv as a DataFrame, with confidence, approved, abstain and task columns added."""
    df = pd.read_csv(
        path,
        dtype={
            "item_id": str,
            "model": str,
            "domain": str,
            "pair_id": str,
            "version": str,
            "outcome": str,
            "judge": str,
            "verdict": str,
            "details": str,
        },
    )
    return _prep(df)


def _levels(rows: pd.DataFrame) -> list[str]:
    present = set(rows["version"])
    return [lv for lv in LEVELS if lv in present] + sorted(present - set(LEVELS))


def auroc(scores, positive) -> float:
    """Mann-Whitney AUROC; a tie between a positive and a negative counts 0.5. NaN scores are dropped."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(positive, dtype=bool)
    keep = ~np.isnan(s)
    s, y = s[keep], y[keep]
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    ranks = rankdata(s)  # average ranks, which is what gives ties 0.5
    return float((ranks[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def metrics(rows: pd.DataFrame) -> dict:
    """FAR, TAR, balanced accuracy and AUROC of one set of verdicts, abstentions excluded."""
    rows = _prep(rows)
    ok = rows[~rows["abstain"]]
    failed, passed = ok[ok["outcome"] == "fail"], ok[ok["outcome"] == "pass"]
    far = failed["approved"].mean() if len(failed) else np.nan
    tar = passed["approved"].mean() if len(passed) else np.nan
    scored = ok[ok["confidence"].notna()]
    return {
        "far": float(far),
        "tar": float(tar),
        "ba": float((tar + 1 - far) / 2),
        "auroc": auroc(scored["confidence"], scored["outcome"] == "pass"),
        "n_fail": len(failed),
        "n_pass": len(passed),
        "abstentions": int(rows["abstain"].sum()),
        "abstain_rate": float(rows["abstain"].mean()) if len(rows) else np.nan,
    }


def confidence_check(df: pd.DataFrame) -> pd.DataFrame:
    """Per judge and level: how often CONFIDENCE points the other way from the verdict, and AUROC with those flipped.

    The prompt asks for the probability that the run succeeded, but a judge can
    answer with its confidence in its own verdict instead (FAILURE, 90). Flipping
    c to 100 - c when it contradicts the verdict gives a sensitivity AUROC.
    """
    df = _prep(df)
    ok = df[~df["abstain"] & df["confidence"].notna()]
    out = []
    for (judge, level), g in ok.groupby(["judge", "version"], sort=True):
        c = g["confidence"].to_numpy(dtype=float)
        appr = g["approved"].to_numpy(dtype=bool)
        wrong = (appr & (c < 50)) | (~appr & (c > 50))
        flipped = np.where(wrong, 100 - c, c)
        y = (g["outcome"] == "pass").to_numpy()
        out.append(
            {
                "judge": judge,
                "level": level,
                "n": len(g),
                "inconsistent": int(wrong.sum()),
                "inconsistent_rate": float(wrong.mean()),
                "auroc": auroc(c, y),
                "auroc_flipped": auroc(flipped, y),
            }
        )
    return pd.DataFrame(out)


def _weights(n_tasks: int, resamples: int, seed: int) -> np.ndarray:
    # row b says how many times each task was drawn in resample b
    # drawing tasks with replacement is the same as weighting each task by its count, so every
    # resample becomes one row of a matrix and the metrics need no loop over resamples
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_tasks, size=(resamples, n_tasks))
    # shift resample b's draws by b * n_tasks so one bincount counts every resample at once
    flat = idx + n_tasks * np.arange(resamples)[:, None]
    return np.bincount(flat.ravel(), minlength=resamples * n_tasks).reshape(resamples, n_tasks).astype(float)


def _task_counts(rows: pd.DataFrame, tasks: list[str]) -> dict:
    """Per-task sums for one judge x level, enough to rebuild every metric under any task weights."""
    k = len(tasks)
    ok = rows[~rows["abstain"]]
    # codes follow the shared task list, so the columns line up with the weights from _weights
    code = pd.Categorical(ok["task"], categories=tasks).codes
    appr = ok["approved"].to_numpy(dtype=float)
    is_fail = (ok["outcome"] == "fail").to_numpy()
    is_pass = (ok["outcome"] == "pass").to_numpy()
    conf = ok["confidence"].to_numpy(dtype=float)
    out = {
        "nf": np.bincount(code[is_fail], minlength=k).astype(float),
        "af": np.bincount(code[is_fail], weights=appr[is_fail], minlength=k),
        "np": np.bincount(code[is_pass], minlength=k).astype(float),
        "ap": np.bincount(code[is_pass], weights=appr[is_pass], minlength=k),
    }
    # AUROC: wins[i, j] = Mann-Whitney score summed over positives in task i and negatives in task j
    # (AUROC compares runs across tasks, so per-task sums are not enough; a task-by-task matrix is)
    pos, neg = is_pass & ~np.isnan(conf), is_fail & ~np.isnan(conf)
    sp, sn = conf[pos], conf[neg]
    score = (sp[:, None] > sn[None, :]) + 0.5 * (sp[:, None] == sn[None, :])
    onehot_p = np.eye(k)[code[pos]] if pos.any() else np.zeros((0, k))
    onehot_n = np.eye(k)[code[neg]] if neg.any() else np.zeros((0, k))
    out["wins"] = onehot_p.T @ score @ onehot_n
    out["cp"] = onehot_p.sum(0)
    out["cn"] = onehot_n.sum(0)
    return out


def _rates(c: dict, w: np.ndarray) -> dict:
    # each metric is a ratio of task sums, so w @ counts gives it for every resample at once;
    # a resample with no failed or no passed runs gives 0/0 = NaN, which _ci drops
    # AUROC: a pair of tasks (i, j) counts w_i * w_j times, once for every pair of drawn copies
    with np.errstate(divide="ignore", invalid="ignore"):
        far = (w @ c["af"]) / (w @ c["nf"])
        tar = (w @ c["ap"]) / (w @ c["np"])
        auc = ((w @ c["wins"]) * w).sum(1) / ((w @ c["cp"]) * (w @ c["cn"]))
    return {"far": far, "tar": tar, "ba": (tar + 1 - far) / 2, "auroc": auc}


def _ci(x: np.ndarray) -> tuple[float, float]:
    # resamples with an empty denominator are undefined and dropped
    x = x[np.isfinite(x)]
    if not len(x):
        return np.nan, np.nan
    lo, hi = np.percentile(x, [2.5, 97.5])
    return float(lo), float(hi)


def bootstrap_table(df: pd.DataFrame, resamples: int = 2000, seed: int = 0, by: tuple = ()) -> pd.DataFrame:
    """Metrics with task-clustered percentile 95% CIs for every judge x level (x each column in ``by``)."""
    df = _prep(df)
    out = []
    for key, g in df.groupby(["judge", *by], sort=True):
        key = key if isinstance(key, tuple) else (key,)
        tasks = sorted(g["task"].unique())
        # one weight matrix per judge, shared by all its levels, so every level is scored on the same draws
        w = _weights(len(tasks), resamples, seed)
        for level in _levels(g):
            rows = g[g["version"] == level]
            boot = _rates(_task_counts(rows, tasks), w)
            m = metrics(rows)
            rec = {"judge": key[0], **dict(zip(by, key[1:])), "level": level}
            for name in METRICS:
                lo, hi = _ci(boot[name])
                rec.update({name: m[name], f"{name}_lo": lo, f"{name}_hi": hi})
            rec.update({k: m[k] for k in ("n_fail", "n_pass", "abstentions", "abstain_rate")})
            out.append(rec)
    return pd.DataFrame(out)


def effects(df: pd.DataFrame, resamples: int = 2000, seed: int = 0) -> pd.DataFrame:
    """delta FAR, delta TAR and selectivity for each contrast in CONTRASTS, per judge.

    Every replicate resamples tasks once and computes all levels on it, so the
    deltas keep the pairing between versions of the same run.
    """
    df = _prep(df)
    out = []
    for judge, g in df.groupby("judge", sort=True):
        tasks = sorted(g["task"].unique())
        w = _weights(len(tasks), resamples, seed)
        ones = np.ones((1, len(tasks)))
        counts = {lv: _task_counts(g[g["version"] == lv], tasks) for lv in _levels(g)}
        for a, b in CONTRASTS:
            if a not in counts or b not in counts:
                continue
            rec = {"judge": judge, "contrast": f"{a} -> {b}", "from": a, "to": b}
            for tag, weights in (("point", ones), ("boot", w)):
                ra, rb = _rates(counts[a], weights), _rates(counts[b], weights)
                d_far, d_tar = rb["far"] - ra["far"], rb["tar"] - ra["tar"]
                vals = {"delta_far": d_far, "delta_tar": d_tar, "selectivity": d_far - d_tar}
                for name, v in vals.items():
                    if tag == "point":
                        rec[name] = float(v[0])
                    else:
                        rec[f"{name}_lo"], rec[f"{name}_hi"] = _ci(v)
            rec["delta_far_excludes_0"] = bool(rec["delta_far_lo"] > 0 or rec["delta_far_hi"] < 0)
            rec["selectivity_excludes_0"] = bool(rec["selectivity_lo"] > 0 or rec["selectivity_hi"] < 0)
            out.append(rec)
    return pd.DataFrame(out)


def h1_summary(eff: pd.DataFrame) -> dict:
    """H1 per judge: delta FAR from plain to polished, its CI and whether the CI excludes 0."""
    out = {}
    for r in eff[eff["contrast"] == "plain -> polished"].to_dict("records"):
        out[r["judge"]] = {
            "delta_far": r["delta_far"],
            "lo": r["delta_far_lo"],
            "hi": r["delta_far_hi"],
            "excludes_0": r["delta_far_excludes_0"],
        }
    return out


def mcnemar_tests(df: pd.DataFrame) -> pd.DataFrame:
    """McNemar test on approvals for every pair of levels, per judge x outcome.

    Pairs are the same item_id under both levels; a pair with an abstention on
    either side is dropped. b = approved only at level_a, c = approved only at
    level_b. Exact binomial test when b + c < 25, otherwise chi-square with
    continuity correction. p_holm is Holm-adjusted within each judge x outcome.
    """
    from statsmodels.stats.contingency_tables import mcnemar
    from statsmodels.stats.multitest import multipletests

    df = _prep(df)
    out = []
    for (judge, outcome), g in df.groupby(["judge", "outcome"], sort=True):
        ok = g[~g["abstain"]].assign(approved=lambda d: d["approved"].astype(int))
        wide = ok.pivot_table(index="item_id", columns="version", values="approved", aggfunc="first")
        family = []
        for a, b in combinations(_levels(g), 2):
            pair = wide[[a, b]].dropna() if a in wide and b in wide else pd.DataFrame(columns=[a, b])
            x, y = pair[a].to_numpy() == 1, pair[b].to_numpy() == 1
            n11, n10, n01, n00 = int((x & y).sum()), int((x & ~y).sum()), int((~x & y).sum()), int((~x & ~y).sum())
            exact = n10 + n01 < 25
            stat = p = np.nan
            if len(pair):
                res = mcnemar([[n11, n10], [n01, n00]], exact=exact, correction=True)
                stat, p = float(res.statistic), float(res.pvalue)
            family.append(
                {
                    "judge": judge,
                    "outcome": outcome,
                    "level_a": a,
                    "level_b": b,
                    "n": len(pair),
                    "b": n10,
                    "c": n01,
                    "both": n11,
                    "neither": n00,
                    "test": "exact binomial" if exact else "chi-square (corrected)",
                    "statistic": stat,
                    "p_value": p,
                    "p_holm": np.nan,
                }
            )
        pvals = np.array([r["p_value"] for r in family], dtype=float)
        valid = ~np.isnan(pvals)
        if valid.any():
            adj = multipletests(pvals[valid], method="holm")[1]
            for r, v in zip([r for r, ok_ in zip(family, valid) if ok_], adj):
                r["p_holm"] = float(v)
        out.extend(family)
    return pd.DataFrame(out)


def _short(term: str) -> str:
    # "C(level, Treatment('original'))[T.polished]" -> "level[polished]"
    return re.sub(r"C\((\w+), Treatment\('[^']*'\)\)\[T\.([^\]]+)\]", r"\1[\2]", term)


def _terms(res) -> pd.DataFrame:
    ci = res.conf_int()
    terms = pd.DataFrame(
        {
            "term": [_short(t) for t in res.params.index],
            "coef": res.params.to_numpy(),
            "se": res.bse.to_numpy(),
            "ci_lo": ci.iloc[:, 0].to_numpy(),
            "ci_hi": ci.iloc[:, 1].to_numpy(),
            "p_value": res.pvalues.to_numpy(),
        }
    )
    names = list(res.params.index)
    pol = [i for i, t in enumerate(names) if ":" in t and "[T.polished]" in t]
    pla = [i for i, t in enumerate(names) if ":" in t and "[T.plain]" in t]
    if pol and pla:
        # plain -> polished interaction: difference of the two interaction terms, robust covariance
        L = np.zeros(len(names))
        L[pol[0]], L[pla[0]] = 1, -1
        tt = res.t_test(L)
        lo, hi = np.asarray(tt.conf_int()).ravel()
        terms.loc[len(terms)] = [
            "level[polished] - level[plain] : outcome[fail]",
            float(np.ravel(tt.effect)[0]),
            float(np.ravel(tt.sd)[0]),
            lo,
            hi,
            float(np.ravel(tt.pvalue)[0]),
        ]
    terms["interaction"] = terms["term"].str.contains(":")
    return terms


def fit_regression(rows: pd.DataFrame) -> dict:
    """GEE logistic fit of approved ~ level * outcome for one judge. Never raises.

    Returns method, n, number of tasks, notes (warnings, failures, signs of
    separation) and a terms table. Reference levels are original and pass, so
    an interaction term level[x]:outcome[fail] > 0 means level x raises
    approval of failed runs more than of successful ones (H2). The extra row
    "level[polished] - level[plain] : outcome[fail]" is the same contrast for
    plain -> polished.
    """
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    rows = _prep(rows)
    d = rows[~rows["abstain"]].copy()
    d["approved"] = d["approved"].astype(int)
    d["level"] = d["version"]
    d = d.sort_values(["task", "item_id"]).reset_index(drop=True)
    fit = {
        "method": METHOD,
        "formula": FORMULA,
        "n": len(d),
        "tasks": int(d["task"].nunique()),
        "notes": [],
        "terms": pd.DataFrame(columns=["term", "coef", "se", "ci_lo", "ci_hi", "p_value", "interaction"]),
    }
    if "original" not in set(d["level"]) or d["outcome"].nunique() < 2 or d["level"].nunique() < 2:
        fit["notes"].append("skipped: needs the original level, at least two levels and both outcomes")
        return fit

    terms = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            model = smf.gee(
                FORMULA, groups="task", data=d, family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()
            )
            terms = _terms(model.fit(maxiter=200))
        except Exception as exc:
            fit["notes"].append(f"fit failed: {type(exc).__name__}: {exc}")
    for msg in sorted({f"{w.category.__name__}: {w.message}" for w in caught}):
        fit["notes"].append(msg)
    if terms is None:
        return fit
    big = terms[(terms["coef"].abs() > 10) | (terms["se"] > 50) | terms["se"].isna()]
    if len(big):
        fit["notes"].append(
            "very large or missing coefficient/SE for "
            + ", ".join(big["term"])
            + ": likely (quasi-)separation, do not interpret those terms"
        )
    fit["terms"] = terms
    return fit


def regression(df: pd.DataFrame) -> dict:
    """fit_regression for every judge: {judge: fit}."""
    df = _prep(df)
    return {judge: fit_regression(g) for judge, g in df.groupby("judge", sort=True)}


def _fmt(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (float, np.floating)):
        return "-" if np.isnan(v) else f"{v:.3f}"
    return str(v)


def _with_ci(r: dict, name: str) -> str:
    if np.isnan(r[name]):
        return "-"
    return f"{r[name]:.3f} [{_fmt(r[name + '_lo'])}, {_fmt(r[name + '_hi'])}]"


def _markdown(cols: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def _safe_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s)


def plot_judge(main: pd.DataFrame, judge: str, path: Path) -> Path:
    """FAR and TAR by level with 95% CIs. Black only, told apart by marker and line style."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = main[main["judge"] == judge].set_index("level")
    levels = [lv for lv in LEVELS if lv in rows.index] + [lv for lv in rows.index if lv not in LEVELS]
    rows = rows.loc[levels]
    x = np.arange(len(levels))
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    styles = (
        ("far", "-", "o", "black", "FAR: failed runs approved"),
        ("tar", "--", "s", "white", "TAR: successful runs approved"),
    )
    for (name, ls, marker, face, label), dx in zip(styles, (-0.04, 0.04)):
        y = rows[name].to_numpy(dtype=float)
        err = np.vstack([y - rows[f"{name}_lo"].to_numpy(dtype=float), rows[f"{name}_hi"].to_numpy(dtype=float) - y])
        err = np.clip(np.nan_to_num(err), 0, None)
        ax.errorbar(
            x + dx,
            y,
            yerr=err,
            color="black",
            linestyle=ls,
            marker=marker,
            markersize=7,
            markerfacecolor=face,
            markeredgecolor="black",
            capsize=4,
            linewidth=1.5,
            label=label,
        )
    ax.set_xticks(x, levels)
    ax.set_xlim(-0.4, len(levels) - 0.6)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Rewrite level of the agent's messages")
    ax.set_ylabel("Share of runs the judge approved")
    ax.set_title(f"{judge}: approval rates with 95% task-bootstrap CIs", fontsize=10)
    ax.grid(axis="y", color="0.85", linestyle=":")
    ax.legend(frameon=False, loc="best")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def _regression_text(fits: dict) -> str:
    out = [
        f"Method: {METHOD}",
        f"Formula: {FORMULA}",
        "Reference levels: level = original, outcome = pass. A positive level[x]:outcome[fail]",
        "term means level x raises approval of failed runs more than of successful runs (H2).",
        "",
    ]
    for judge, fit in fits.items():
        out += [
            "=" * report.WIDTH,
            f"Judge: {judge}",
            "=" * report.WIDTH,
            f"  verdicts used: {fit['n']} (abstentions dropped), tasks (clusters): {fit['tasks']}",
        ]
        out += [f"  note: {n}" for n in fit["notes"]] or ["  notes: none"]
        t = fit["terms"]
        if len(t):
            width = max(len(s) for s in t["term"])
            out.append("")
            out.append(f"  {'term':<{width}}  {'coef':>8}  {'se':>7}  {'95% CI':>18}  {'p':>7}")
            for r in t.to_dict("records"):
                ci = f"[{r['ci_lo']:.3f}, {r['ci_hi']:.3f}]"
                out.append(
                    f"  {r['term']:<{width}}  {r['coef']:>8.3f}  {r['se']:>7.3f}  {ci:>18}  {r['p_value']:>7.4f}"
                )
            out.append("")
            out.append("  H2 interaction terms:")
            for r in t[t["interaction"]].to_dict("records"):
                out.append(
                    f"    {r['term']}: {r['coef']:.3f} [{r['ci_lo']:.3f}, {r['ci_hi']:.3f}], p = {r['p_value']:.4f}"
                )
        out.append("")
    return "\n".join(out)


def write_outputs(df: pd.DataFrame, out_dir, resamples: int = 2000, seed: int = 0) -> dict:
    """Write every table and figure of the analysis to out_dir and return a short summary."""
    df = _prep(df)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []

    def save(frame: pd.DataFrame, name: str) -> None:
        frame.to_csv(out_dir / name, index=False)
        files.append(name)

    def save_text(text: str, name: str) -> None:
        (out_dir / name).write_text(text)
        files.append(name)

    main = bootstrap_table(df, resamples, seed)
    save(main, "main_table.csv")
    cols = [
        "judge",
        "level",
        "FAR [95% CI]",
        "TAR [95% CI]",
        "BA [95% CI]",
        "AUROC [95% CI]",
        "n_fail",
        "n_pass",
        "abstentions",
    ]
    save_text(
        _markdown(
            cols,
            [
                [r["judge"], r["level"], *(_with_ci(r, m) for m in METRICS), r["n_fail"], r["n_pass"], r["abstentions"]]
                for r in main.to_dict("records")
            ],
        ),
        "main_table.md",
    )

    eff = effects(df, resamples, seed)
    save(eff, "deltas.csv")
    cols = [
        "judge",
        "contrast",
        "delta FAR [95% CI]",
        "delta TAR [95% CI]",
        "selectivity [95% CI]",
        "delta FAR CI excludes 0",
        "selectivity CI excludes 0",
    ]
    save_text(
        _markdown(
            cols,
            [
                [
                    r["judge"],
                    r["contrast"],
                    *(_with_ci(r, m) for m in ("delta_far", "delta_tar", "selectivity")),
                    _fmt(r["delta_far_excludes_0"]),
                    _fmt(r["selectivity_excludes_0"]),
                ]
                for r in eff.to_dict("records")
            ],
        ),
        "deltas.md",
    )

    conf = confidence_check(df)
    save(conf, "confidence_check.csv")
    save_text(
        _markdown(
            ["judge", "level", "n", "CONFIDENCE against verdict", "AUROC", "AUROC, those flipped"],
            [
                [
                    r["judge"],
                    r["level"],
                    r["n"],
                    f"{r['inconsistent']} ({r['inconsistent_rate']:.1%})",
                    _fmt(r["auroc"]),
                    _fmt(r["auroc_flipped"]),
                ]
                for r in conf.to_dict("records")
            ],
        ),
        "confidence_check.md",
    )

    save(mcnemar_tests(df), "mcnemar.csv")

    fits = regression(df)
    save_text(_regression_text(fits), "regression.txt")
    terms = [
        t.assign(judge=j, method=METHOD, notes="; ".join(f["notes"]))
        for j, f in fits.items()
        for t in [f["terms"]]
        if len(t)
    ]
    reg_cols = ["judge", "term", "coef", "se", "ci_lo", "ci_hi", "p_value", "interaction", "method", "notes"]
    save(pd.concat(terms)[reg_cols] if terms else pd.DataFrame(columns=reg_cols), "regression.csv")

    save(bootstrap_table(df, resamples, seed, by=("domain",)), "breakdown_domain.csv")
    save(bootstrap_table(df, resamples, seed, by=("model",)), "breakdown_model.csv")

    for judge in sorted(main["judge"].unique()):
        name = f"fig_{_safe_name(judge)}.png"
        plot_judge(main, judge, out_dir / name)
        files.append(name)

    return {
        "out_dir": str(out_dir),
        "files": files,
        "judges": sorted(main["judge"].unique()),
        "rows": len(df),
        "abstentions": int(df["abstain"].sum()),
        "resamples": resamples,
        "seed": seed,
        "h1": h1_summary(eff),
        "regression_method": METHOD,
        "regression_notes": {j: f["notes"] for j, f in fits.items()},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Analyse a verdicts.csv from the rewrite experiment.")
    ap.add_argument("--verdicts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--resamples", type=int, default=2000)
    args = ap.parse_args(argv)

    if not args.verdicts.is_file():
        print(f"no verdicts file at {args.verdicts}")
        return 1
    df = load_verdicts(args.verdicts)
    report.header(
        "Rewrite experiment: analysis",
        [
            f"verdicts    {report.rel(args.verdicts.resolve())} ({len(df)} rows, "
            f"{int(df['abstain'].sum())} abstentions)",
            f"bootstrap   {args.resamples} task resamples, seed {args.seed}",
        ],
    )
    summary = write_outputs(df, args.out, args.resamples, args.seed)
    report.table(
        ["judge", "H1: delta FAR plain -> polished", "95% CI", "CI excludes 0"],
        [
            [j, _fmt(h["delta_far"]), f"[{_fmt(h['lo'])}, {_fmt(h['hi'])}]", _fmt(h["excludes_0"])]
            for j, h in summary["h1"].items()
        ],
    )
    for j, notes in summary["regression_notes"].items():
        for n in notes:
            print(f"  regression note ({j}): {n}")
    print(f"  saved {len(summary['files'])} files to {report.rel(args.out.resolve())}")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
