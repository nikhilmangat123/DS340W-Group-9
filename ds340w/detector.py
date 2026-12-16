#!/usr/bin/env python3
"""Study 3: small trained detectors of failed runs (docs/study3-plan.md).

Every saved τ-bench run is rendered three ways (full, narration, structure)
and scored out of fold with 5-fold GroupKFold by (domain, task_id), so no run
is scored by a model that saw any run of its task. Model A is TF-IDF +
logistic regression, model B mean-pooled sentence embeddings + logistic
regression. C and the pass/fail threshold come from an inner GroupKFold on
the training fold only.

    python ds340w/detector.py --models tfidf embed
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402
from ds340w.pipeline import render, spans  # noqa: E402

VIEWS = ("full", "narration", "structure")
MODELS = {"tfidf": "TF-IDF + LR", "embed": "MiniLM + LR"}
SEED = 0
CS = (0.1, 1.0, 10.0)
OUTER, INNER = 5, 3
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
OUT = agentic.REPO_ROOT / "reports" / "study3"
CACHE = report.RESULTS_DIR / "cache" / "embeddings"
EVAL_VERDICTS = agentic.REPO_ROOT / "reports" / "study1" / "verdicts.csv"


def run_id(r: dict) -> str:
    return f"{r['model']}/{r['domain']}/{r['task_id']}/{r['trial']}"


def view_text(traj: list[dict], view: str) -> str:
    # render.transcript never includes the system message, so the policy is not in any view
    if view == "full":
        return render.transcript(traj)
    if view == "narration":
        return "\n".join(spans.narration_text(traj))
    if view == "structure":
        return render.transcript(traj, hide_agent=True)
    raise ValueError(f"unknown view {view!r}")


def load_runs() -> pd.DataFrame:
    rows = []
    for r in agentic.load_tau_runs():
        rows.append(
            {
                "item_id": run_id(r),
                "model": r["model"],
                "domain": r["domain"],
                "task_id": r["task_id"],
                "trial": r["trial"],
                "y": int(r["reward"] == 1),
                "group": f"{r['domain']}/{r['task_id']}",
            }
        )
    return pd.DataFrame(rows)


def leakage(run: dict, texts: dict) -> list[str]:
    """What a rendered view must never contain: the reward, the hidden instruction, the expected actions."""
    task = run["info"]["task"]
    bad = [task["instruction"], "reward_info", "r_actions", "gt_data_hash"]
    if task["actions"]:
        # an empty action list is "[]", which also appears in ordinary tool results
        bad += [json.dumps(task["actions"]), json.dumps(task["actions"], sort_keys=True)]
    out = []
    for view, text in texts.items():
        for b in bad:
            if b and b in text:
                out.append(f"{run_id(run)} {view}: contains {b[:40]!r}")
    return out


# --------------------------------------------------------------------------
# cross-validation
# --------------------------------------------------------------------------


def outer_folds(groups) -> list[tuple[np.ndarray, np.ndarray]]:
    from sklearn.model_selection import GroupKFold

    # a group is domain/task_id, so every trial of a task, from both agent models, lands in one fold;
    # GroupKFold does not shuffle, so the folds are the same on every run
    idx = np.arange(len(groups))
    return list(GroupKFold(n_splits=OUTER).split(idx, groups=groups))


def best_threshold(y, scores) -> float:
    """The cut that maximizes balanced accuracy (score >= cut means pass); the lowest such cut on ties."""
    y = np.asarray(y)
    scores = np.asarray(scores, dtype=float)
    best, best_ba = 0.5, -1.0
    # balanced accuracy only changes at an observed score, so those are the only cuts worth trying;
    # np.unique is sorted and the test is strict, which keeps the lowest cut on a tie
    for t in np.unique(scores):
        pred = scores >= t
        tpr = pred[y == 1].mean() if (y == 1).any() else 0.0
        tnr = (~pred[y == 0]).mean() if (y == 0).any() else 0.0
        ba = (tpr + tnr) / 2
        if ba > best_ba:
            best, best_ba = float(t), ba
    return best


def make_pipe(kind: str, C: float):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    # scikit-learn 1.10 names the penalty alpha = 1 / C; the plan's C grid is kept as C
    lr = LogisticRegression(alpha=1.0 / C, class_weight="balanced", max_iter=5000, random_state=SEED)
    if kind == "tfidf":
        return make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2), lr)
    return make_pipeline(StandardScaler(), lr)


def choose(kind: str, X, y, groups, train_idx) -> tuple[float, float]:
    """C by inner GroupKFold AUROC, then the threshold from that C's inner out-of-fold scores."""
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import GroupKFold

    # inner folds split the training fold only, so the outer test runs play no part in picking C or the cut
    inner = list(GroupKFold(n_splits=INNER).split(train_idx, groups=groups[train_idx]))
    best = None
    for C in CS:
        oof = np.zeros(len(train_idx))
        for tr, va in inner:
            pipe = make_pipe(kind, C).fit(X[train_idx[tr]], y[train_idx[tr]])
            oof[va] = pipe.predict_proba(X[train_idx[va]])[:, 1]
        # AUROC does not depend on a cut, so C can be picked before the threshold is
        auc = roc_auc_score(y[train_idx], oof)
        if best is None or auc > best[1]:
            best = (C, auc, oof)
    C, _, oof = best
    # the cut comes from out-of-fold scores; scores on the model's own training runs would be too confident
    return C, best_threshold(y[train_idx], oof)


def fit_predict(kind: str, X, y, groups, train_idx, test_idx) -> dict:
    C, cut = choose(kind, X, y, groups, train_idx)
    # refit on the whole training fold with the chosen C and keep the inner cut, which is not tuned again
    pipe = make_pipe(kind, C).fit(X[train_idx], y[train_idx])
    scores = pipe.predict_proba(X[test_idx])[:, 1]
    return {"scores": scores, "C": C, "threshold": cut}


def cross_validate(kind: str, X, y, groups) -> pd.DataFrame:
    rows = []
    for k, (train_idx, test_idx) in enumerate(outer_folds(groups)):
        res = fit_predict(kind, X, y, groups, train_idx, test_idx)
        for i, s in zip(test_idx, res["scores"]):
            rows.append(
                {
                    "row": i,
                    "fold": k,
                    "score": float(s),
                    "decision": "pass" if s >= res["threshold"] else "fail",
                    "C": res["C"],
                    "threshold": res["threshold"],
                }
            )
    return pd.DataFrame(rows).sort_values("row").reset_index(drop=True)


# --------------------------------------------------------------------------
# features for model B
# --------------------------------------------------------------------------


def embed(texts: list[str], view: str) -> np.ndarray:
    """Mean of the chunk embeddings of each text; chunks fill the model's token limit. Cached on disk."""
    key = hashlib.sha256(json.dumps([EMBED_MODEL, texts]).encode()).hexdigest()[:16]
    path = CACHE / f"{view}-{key}.npy"
    if path.exists():
        return np.load(path)
    from sentence_transformers import SentenceTransformer

    m = SentenceTransformer(EMBED_MODEL, device="cpu")
    tok = m.tokenizer
    size = m.max_seq_length - 2  # room for the start and end tokens
    chunks, owner = [], []
    for i, t in enumerate(texts):
        ids = tok(t or "(no text)", add_special_tokens=False)["input_ids"]
        for j in range(0, max(len(ids), 1), size):
            chunks.append(tok.decode(ids[j : j + size]))
            owner.append(i)
    vecs = m.encode(chunks, batch_size=64, show_progress_bar=False, convert_to_numpy=True)
    owner = np.array(owner)
    out = np.vstack([vecs[owner == i].mean(axis=0) for i in range(len(texts))])
    CACHE.mkdir(parents=True, exist_ok=True)
    np.save(path, out)
    return out


# --------------------------------------------------------------------------
# what model A uses
# --------------------------------------------------------------------------


def top_ngrams(texts, y, groups, keep, n: int = 25) -> pd.DataFrame:
    """Model A refit on the runs in keep (everything but the evaluation runs); the strongest n-grams each way."""
    idx = np.flatnonzero(keep)
    C, _ = choose("tfidf", texts, y, groups, idx)
    pipe = make_pipe("tfidf", C).fit(texts[idx], y[idx])
    vocab = pipe[0].get_feature_names_out()
    coef = pipe[-1].coef_[0]
    order = np.argsort(coef)
    rows = [
        {"direction": "success", "rank": r + 1, "ngram": vocab[i], "weight": float(coef[i])}
        for r, i in enumerate(order[::-1][:n])
    ]
    rows += [
        {"direction": "failure", "rank": r + 1, "ngram": vocab[i], "weight": float(coef[i])}
        for r, i in enumerate(order[:n])
    ]
    return pd.DataFrame(rows).assign(C=C)


def eval_ids(path=EVAL_VERDICTS) -> set[str]:
    v = pd.read_csv(path, usecols=["item_id", "version", "judge"])
    return set(v[(v["version"] == "original") & (v["judge"] == "detection_gpt4o")]["item_id"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Train and score the Study 3 detectors out of fold.")
    ap.add_argument("--models", nargs="+", choices=list(MODELS), default=["tfidf"])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    runs = agentic.load_tau_runs()
    meta = load_runs()
    texts = {v: np.array([view_text(r["traj"], v) for r in runs], dtype=object) for v in VIEWS}
    problems = [p for i, r in enumerate(runs) for p in leakage(r, {v: texts[v][i] for v in VIEWS})]
    report.header(
        "Study 3: trained detectors",
        [
            f"{len(runs)} runs, {meta['y'].sum()} successes, {meta['group'].nunique()} tasks",
            f"leakage check: {len(problems)} problems",
        ],
    )
    if problems:
        for p in problems[:20]:
            print("  " + p)
        return 1
    y, groups = meta["y"].to_numpy(), meta["group"].to_numpy()
    timing, preds = [], []
    for kind in args.models:
        for view in VIEWS:
            t0 = time.time()
            X = texts[view] if kind == "tfidf" else embed(list(texts[view]), view)
            t_feat = time.time() - t0
            cv = cross_validate(kind, X, y, groups)
            took = time.time() - t0
            timing.append(
                {"model": MODELS[kind], "view": view, "features_s": round(t_feat, 1), "total_s": round(took, 1)}
            )
            preds.append(
                meta.iloc[cv["row"]]
                .reset_index(drop=True)
                .drop(columns="group")
                .assign(
                    detector=MODELS[kind],
                    view=view,
                    score=cv["score"],
                    decision=cv["decision"],
                    fold=cv["fold"],
                    C=cv["C"],
                    threshold=cv["threshold"],
                )
            )
            print(f"  {MODELS[kind]:<12} {view:<10} {took:6.1f}s  C per fold {sorted(cv.groupby('fold')['C'].first())}")
    old = args.out / "predictions.csv"
    keep = pd.read_csv(old) if old.exists() else pd.DataFrame()
    new = pd.concat(preds, ignore_index=True)
    if len(keep):
        keep = keep[~keep["detector"].isin(new["detector"].unique())]
    pd.concat([keep, new], ignore_index=True).to_csv(old, index=False)
    t = pd.DataFrame(timing)
    tpath = args.out / "timing.csv"
    if tpath.exists():
        prev = pd.read_csv(tpath)
        t = pd.concat([prev[~prev["model"].isin(t["model"].unique())], t], ignore_index=True)
    t.to_csv(tpath, index=False)

    if "tfidf" in args.models:
        keep_mask = ~meta["item_id"].isin(eval_ids()).to_numpy()
        top_ngrams(texts["full"], y, groups, keep_mask).to_csv(args.out / "top_ngrams.csv", index=False)
    print(f"  saved {report.rel(args.out)}/predictions.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
