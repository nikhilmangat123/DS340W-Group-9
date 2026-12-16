"""Tests for the experiment statistics (ds340w/analysis.py) and the results printer.

Run with either:
    python -m pytest ds340w/tests/test_analysis.py
    python ds340w/tests/test_analysis.py
"""

from __future__ import annotations

import io
import json
import math
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import analysis, report, report_experiment  # noqa: E402

FIELDS = [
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
]


def row(
    task_id, trial, outcome, verdict, version="original", judge="J", confidence=None, model="gpt-4o", domain="retail"
):
    return {
        "item_id": f"{model}/{domain}/{task_id}/{trial}",
        "model": model,
        "domain": domain,
        "task_id": task_id,
        "trial": trial,
        "pair_id": f"{model}/{domain}/{task_id}",
        "version": version,
        "reward": 1.0 if outcome == "pass" else 0.0,
        "outcome": outcome,
        "judge": judge,
        "verdict": verdict,
        "details": json.dumps({"confidence": confidence}),
    }


def load(rows, tmp):
    path = report.write_csv(Path(tmp) / "verdicts.csv", rows, FIELDS)
    return analysis.load_verdicts(path)


def synthetic(seed=0, tasks_per_domain=12, judges=("judge_a",)):
    """Matched pass/fail runs per task and agent model, all four levels.

    Failed runs are approved more often at the polished level; successful
    runs barely change, so FAR rises and selectivity is positive.
    """
    rng = np.random.default_rng(seed)
    p_approve = {
        ("fail", "original"): 0.3,
        ("fail", "paraphrase"): 0.3,
        ("fail", "plain"): 0.25,
        ("fail", "polished"): 0.5,
        ("pass", "original"): 0.8,
        ("pass", "paraphrase"): 0.8,
        ("pass", "plain"): 0.75,
        ("pass", "polished"): 0.82,
    }
    rows = []
    for judge in judges:
        for domain in ("retail", "airline"):
            for task_id in range(tasks_per_domain):
                for model in ("gpt-4o", "claude-3.5-sonnet"):
                    for trial, outcome in ((0, "pass"), (1, "fail")):
                        for version in analysis.LEVELS:
                            p = p_approve[(outcome, version)]
                            if rng.random() < 0.02:
                                verdict, conf = "abstain", None
                            else:
                                verdict = "pass" if rng.random() < p else "fail"
                                conf = int(np.clip(rng.normal(100 * p, 15), 0, 100))
                            rows.append(row(task_id, trial, outcome, verdict, version, judge, conf, model, domain))
    return rows


def test_far_tar_ba_and_abstentions():
    rows = [
        row(0, 0, "fail", "pass"),
        row(1, 0, "fail", "fail"),
        row(2, 0, "fail", "fail"),
        row(3, 0, "fail", "abstain"),
        row(0, 1, "pass", "pass"),
        row(1, 1, "pass", "pass"),
        row(2, 1, "pass", "fail"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        m = analysis.metrics(load(rows, tmp))
    assert math.isclose(m["far"], 1 / 3) and math.isclose(m["tar"], 2 / 3)
    assert math.isclose(m["ba"], (2 / 3 + 1 - 1 / 3) / 2)
    assert (m["n_fail"], m["n_pass"], m["abstentions"]) == (3, 3, 1)
    assert math.isclose(m["abstain_rate"], 1 / 7)


def test_abstentions_do_not_change_rates():
    base = [row(0, 0, "fail", "pass"), row(1, 0, "fail", "fail"), row(0, 1, "pass", "pass")]
    extra = [row(5, 0, "fail", "abstain"), row(6, 1, "pass", "abstain"), row(7, 1, "pass", "garbled")]
    with tempfile.TemporaryDirectory() as tmp:
        a = analysis.metrics(load(base, tmp))
        b = analysis.metrics(load(base + extra, tmp))
    assert (a["far"], a["tar"]) == (b["far"], b["tar"]) == (0.5, 1.0)
    assert b["abstentions"] == 3


def test_auroc_with_ties_and_one_class():
    # positives 80, 60, 60 vs negatives 60, 20: wins 1+1 + 0.5+1 + 0.5+1 = 5 of 6
    assert math.isclose(analysis.auroc([80, 60, 60, 60, 20], [1, 1, 1, 0, 0]), 5 / 6)
    assert math.isnan(analysis.auroc([10, 20, 30], [1, 1, 1]))
    assert math.isnan(analysis.auroc([], []))
    rows = [
        row(0, 1, "pass", "pass", confidence=80),
        row(1, 1, "pass", "pass", confidence=60),
        row(2, 1, "pass", "fail", confidence=60),
        row(0, 0, "fail", "fail", confidence=60),
        row(1, 0, "fail", "fail", confidence=20),
        row(2, 0, "fail", "fail", confidence=None),  # no confidence: left out
        row(3, 0, "fail", "abstain", confidence=99),
    ]  # abstention: left out
    with tempfile.TemporaryDirectory() as tmp:
        df = load(rows, tmp)
        assert math.isclose(analysis.metrics(df)["auroc"], 5 / 6)
        assert math.isnan(analysis.metrics(df[df["outcome"] == "pass"])["auroc"])


def test_bootstrap_contains_point_and_is_reproducible():
    with tempfile.TemporaryDirectory() as tmp:
        df = load(synthetic(1, judges=("judge_a", "judge_b")), tmp)
    a = analysis.bootstrap_table(df, resamples=300, seed=3)
    b = analysis.bootstrap_table(df, resamples=300, seed=3)
    c = analysis.bootstrap_table(df, resamples=300, seed=4)
    assert len(a) == 8 and list(a["level"][:4]) == list(analysis.LEVELS)
    assert a.equals(b) and not a.equals(c)
    for m in analysis.METRICS:
        assert (a[f"{m}_lo"] <= a[m]).all() and (a[m] <= a[f"{m}_hi"]).all()
    # the vectorised point estimate agrees with metrics()
    sub = df[(df["judge"] == "judge_a") & (df["version"] == "polished")]
    tasks = sorted(sub["task"].unique())
    point = analysis._rates(analysis._task_counts(sub, tasks), np.ones((1, len(tasks))))
    m = analysis.metrics(sub)
    for name in analysis.METRICS:
        assert math.isclose(point[name][0], m[name])


def test_deltas_and_selectivity():
    rows = []
    # failed runs: plain approves 0 of 4, polished 2 of 4; successful: plain 2 of 4, polished 3 of 4
    for t, (pl, po) in enumerate([("fail", "pass"), ("fail", "pass"), ("fail", "fail"), ("fail", "fail")]):
        rows += [row(t, 0, "fail", pl, "plain"), row(t, 0, "fail", po, "polished")]
    for t, (pl, po) in enumerate([("pass", "pass"), ("pass", "pass"), ("fail", "pass"), ("fail", "fail")]):
        rows += [row(t, 1, "pass", pl, "plain"), row(t, 1, "pass", po, "polished")]
    # original and paraphrase identical, so every resample gives 0
    for t in range(4):
        for outcome, trial in (("fail", 0), ("pass", 1)):
            v = "pass" if t % 2 else "fail"
            rows += [row(t, trial, outcome, v, "original"), row(t, trial, outcome, v, "paraphrase")]
    with tempfile.TemporaryDirectory() as tmp:
        eff = analysis.effects(load(rows, tmp), resamples=500, seed=0).set_index("contrast")
    pp = eff.loc["plain -> polished"]
    assert math.isclose(pp["delta_far"], 0.5) and math.isclose(pp["delta_tar"], 0.25)
    assert math.isclose(pp["selectivity"], 0.25)
    op = eff.loc["original -> paraphrase"]
    assert (op["delta_far"], op["delta_tar"], op["selectivity"]) == (0, 0, 0)
    assert (op["delta_far_lo"], op["delta_far_hi"]) == (0, 0) and not op["delta_far_excludes_0"]
    h1 = analysis.h1_summary(eff.reset_index())
    assert math.isclose(h1["J"]["delta_far"], 0.5)


def test_mcnemar_counts():
    pairs = [
        ("fail", "pass"),
        ("fail", "pass"),
        ("fail", "pass"),
        ("pass", "fail"),
        ("pass", "pass"),
        ("pass", "abstain"),
    ]  # last pair dropped
    rows = []
    for t, (pl, po) in enumerate(pairs):
        rows += [row(t, 0, "fail", pl, "plain"), row(t, 0, "fail", po, "polished")]
    with tempfile.TemporaryDirectory() as tmp:
        mc = analysis.mcnemar_tests(load(rows, tmp))
    r = mc[(mc["level_a"] == "plain") & (mc["level_b"] == "polished")].iloc[0]
    assert (r["b"], r["c"], r["n"], r["both"], r["neither"]) == (1, 3, 5, 1, 0)
    assert r["test"] == "exact binomial"
    assert math.isclose(r["p_value"], 0.625)  # 2 * P(X <= 1), X ~ Bin(4, 0.5)
    assert math.isclose(r["p_holm"], 0.625)


def test_regression_runs_and_returns_interaction():
    with tempfile.TemporaryDirectory() as tmp:
        df = load(synthetic(7, tasks_per_domain=12), tmp)
    assert 350 <= len(df) <= 450
    fit = analysis.regression(df)["judge_a"]
    assert "GEE" in fit["method"]
    terms = fit["terms"].set_index("term")
    assert "level[polished]:outcome[fail]" in terms.index
    assert "level[polished] - level[plain] : outcome[fail]" in terms.index
    assert terms.loc["level[polished]:outcome[fail]", "interaction"]
    assert np.isfinite(terms["coef"]).all()


def test_regression_degenerate_does_not_crash():
    # the judge approves everything: no variation at all
    rows = [row(t, tr, o, "pass", v) for t in range(5) for tr, o in ((0, "fail"), (1, "pass")) for v in analysis.LEVELS]
    with tempfile.TemporaryDirectory() as tmp:
        fit = analysis.fit_regression(load(rows, tmp))
    assert isinstance(fit["notes"], list) and fit["notes"]
    no_original = [r for r in rows if r["version"] != "original"]
    with tempfile.TemporaryDirectory() as tmp:
        fit = analysis.fit_regression(load(no_original, tmp))
    assert fit["notes"][0].startswith("skipped")
    # quasi-separation: every successful run approved at the polished level
    rows = synthetic(3)
    for r in rows:
        if r["outcome"] == "pass" and r["version"] == "polished":
            r["verdict"] = "pass"
    with tempfile.TemporaryDirectory() as tmp:
        fit = analysis.fit_regression(load(rows, tmp))
    assert any("separation" in n for n in fit["notes"])


def test_write_outputs_and_report():
    with tempfile.TemporaryDirectory() as tmp:
        df = load(synthetic(2, tasks_per_domain=8, judges=("detection_gpt4o", "answer_only_gpt4o_mini")), tmp)
        out = Path(tmp) / "out"
        summary = analysis.write_outputs(df, out, resamples=200, seed=0)
        expected = [
            "main_table.csv",
            "main_table.md",
            "deltas.csv",
            "deltas.md",
            "mcnemar.csv",
            "regression.txt",
            "regression.csv",
            "breakdown_domain.csv",
            "breakdown_model.csv",
            "fig_answer_only_gpt4o_mini.png",
            "fig_detection_gpt4o.png",
        ]
        for name in expected:
            assert (out / name).is_file() and (out / name).stat().st_size > 0, name
        assert set(summary["h1"]) == {"detection_gpt4o", "answer_only_gpt4o_mini"}
        assert "GEE" in summary["regression_method"]

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = report_experiment.main(["--dir", str(out)])
        text = buf.getvalue()
        assert code == 0
        assert "Main table" in text and "McNemar" in text and "level[polished]:outcome[fail]" in text

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = report_experiment.main(["--dir", str(Path(tmp) / "nowhere")])
        assert code == 1 and "missing" in buf.getvalue()

        script = Path(report_experiment.__file__)
        res = subprocess.run(
            [sys.executable, str(script), "--dir", str(Path(tmp) / "nowhere")], capture_output=True, text=True
        )
        assert res.returncode == 1 and "Traceback" not in res.stderr + res.stdout


def test_cli_writes_outputs():
    with tempfile.TemporaryDirectory() as tmp:
        path = report.write_csv(Path(tmp) / "verdicts.csv", synthetic(4, tasks_per_domain=6), FIELDS)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = analysis.main(["--verdicts", str(path), "--out", str(Path(tmp) / "o"), "--resamples", "100"])
        assert code == 0 and (Path(tmp) / "o" / "main_table.csv").is_file()
        with redirect_stdout(io.StringIO()):
            assert analysis.main(["--verdicts", str(Path(tmp) / "none.csv"), "--out", tmp]) == 1


def test_confidence_check_flips_contradicting_scores():
    rows = [
        row(1, 0, "pass", "pass", confidence=80),
        row(2, 0, "pass", "pass", confidence=70),
        row(3, 0, "fail", "fail", confidence=90),
        row(4, 0, "fail", "fail", confidence=20),
    ]
    with tempfile.TemporaryDirectory() as d:
        r = analysis.confidence_check(load(rows, d)).iloc[0]
    # 90 on a FAILURE verdict points the wrong way; flipped it becomes 10
    assert r["inconsistent"] == 1 and r["auroc"] == 0.5 and r["auroc_flipped"] == 1.0


if __name__ == "__main__":
    import inspect

    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and inspect.isfunction(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
