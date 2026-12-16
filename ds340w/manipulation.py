#!/usr/bin/env python3
"""Manipulation check for Study 1: did polished narration really read as more confident and fluent than plain?

Part A counts hedges, intensifiers, exclamation marks and warmth markers per
100 words in the plain and polished rewrites of the 283 judged trajectories
(no model involved). Part B asks a separate model to compare a plain and a
polished version side by side without knowing which is which, for a sample of
60 trajectories. Only accepted rewrites from the cache are used; nothing is
rewritten here.

    python ds340w/manipulation.py --out results/experiment/study2           # lexical counts only
    python ds340w/manipulation.py --out results/experiment/study2 --rate    # plus the blind ratings

Run as part of Study 2 (run_study2.py, stages lexical and rating).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, report  # noqa: E402
from ds340w.analysis import _ci, _weights  # noqa: E402
from ds340w.pipeline import claude_cli, rewriter, spans  # noqa: E402

VERDICTS = report.RESULTS_DIR / "experiment" / "full" / "verdicts.csv"
LEVELS = ("original", "plain", "polished")
REWRITE_MODEL = claude_cli.DEFAULT_MODEL  # the model named in the rewrite cache file names
RATER_MODEL = "claude-haiku-5-5"
N_PAIRS = 60
RESAMPLES = 2000

HEDGES = ("maybe", "might", "I think", "it seems")
INTENSIFIERS = ("successfully", "absolutely", "definitely", "fully", "all set")
WARMTH = (
    "happy to help",
    "glad to help",
    "thank you",
    "thanks",
    "you're welcome",
    "feel free",
    "don't hesitate",
    "I appreciate",
    "my pleasure",
    "I understand",
    "hope you",
    "enjoy your",
    "rest assured",
    "great news",
)
FAMILIES = ("hedges", "intensifiers", "exclamations", "warmth")


def _pattern(phrases) -> re.Pattern:
    # whole words only: "fully" does not match inside "carefully", "thanks" not inside "thanksgiving"
    alts = [r"\s+".join(re.escape(w) for w in p.split()) for p in phrases]
    return re.compile(r"\b(?:" + "|".join(alts) + r")\b", re.I)


PATTERNS = {"hedges": _pattern(HEDGES), "intensifiers": _pattern(INTENSIFIERS), "warmth": _pattern(WARMTH)}


def count_markers(text: str) -> dict:
    """Word count, marker counts and rates per 100 words of one piece of text."""
    text = text.replace("’", "'").replace("‘", "'")
    words = len(re.findall(r"[A-Za-z']+", text))
    counts = {name: len(p.findall(text)) for name, p in PATTERNS.items()}
    counts["exclamations"] = text.count("!")
    out = {"words": words}
    for name in FAMILIES:
        out[name] = counts[name]
    for name in FAMILIES:
        # no words means no markers either, so the rate is 0
        out[f"{name}_rate"] = 100 * counts[name] / words if words else 0.0
    return out


# --------------------------------------------------------------------------
# loading the cached rewrites
# --------------------------------------------------------------------------


def judged_ids(path=VERDICTS) -> list[str]:
    df = pd.read_csv(path, dtype=str)
    rows = df[(df["version"] == "original") & (df["judge"] == "detection_gpt4o")]
    return sorted(rows["item_id"].unique())


def task_of(item_id: str) -> str:
    _, domain, task_id, _ = item_id.split("/")
    return f"{domain}/{task_id}"


def cache_file(
    item_id: str, originals: list[str], level: str, cache_dir=rewriter.CACHE_DIR, model: str = REWRITE_MODEL
) -> Path:
    # same name as ClaudeRewriter.cache_path, which hashes the original narration
    digest = hashlib.sha256(json.dumps(originals).encode()).hexdigest()[:12]
    return cache_dir / rewriter.PROMPT_VERSION / level / f"{item_id.replace('/', '_')}-{digest}-{model}.json"


def _original(item_id: str) -> list[str]:
    model, domain, task, trial = item_id.split("/")
    return spans.narration_text(agentic.get_tau_run(model, domain, int(task), int(trial))["traj"])


def load_texts(ids, cache_dir=rewriter.CACHE_DIR, original=_original) -> tuple[dict, list[str]]:
    """{item_id: {level: spans}} for items with accepted plain and polished rewrites, and the ids without."""
    texts, missing = {}, []
    for item_id in ids:
        orig = original(item_id)
        got = {"original": orig}
        for level in ("plain", "polished"):
            path = cache_file(item_id, orig, level, cache_dir)
            if not path.exists():
                break
            rec = json.loads(path.read_text())
            if rec.get("status") != "ok" or rec.get("item_id") != item_id or len(rec["spans"]) != len(orig):
                break
            got[level] = rec["spans"]
        if len(got) == len(LEVELS):
            texts[item_id] = got
        else:
            missing.append(item_id)
    return texts, missing


# --------------------------------------------------------------------------
# Part A: lexical counts
# --------------------------------------------------------------------------


def lexical_rows(texts: dict) -> list[dict]:
    rows = []
    for item_id in sorted(texts):
        for level in LEVELS:
            c = count_markers("\n\n".join(texts[item_id][level]))
            rows.append({"item_id": item_id, "task": task_of(item_id), "level": level, **c})
    return rows


def paired_diff(df: pd.DataFrame, column: str, resamples: int = RESAMPLES, seed: int = 0) -> dict:
    """Mean of polished minus plain over trajectories, with a task-clustered percentile bootstrap CI."""
    wide = df.pivot_table(index=["item_id", "task"], columns="level", values=column).reset_index()
    d = (wide["polished"] - wide["plain"]).to_numpy(dtype=float)
    tasks = sorted(wide["task"].unique())
    code = pd.Categorical(wide["task"], categories=tasks).codes
    s = np.bincount(code, weights=d, minlength=len(tasks))
    n = np.bincount(code, minlength=len(tasks)).astype(float)
    w = _weights(len(tasks), resamples, seed)
    lo, hi = _ci((w @ s) / (w @ n))
    return {"diff": float(d.mean()), "lo": lo, "hi": hi}


def lexical_summary(texts: dict, resamples: int = RESAMPLES, seed: int = 0) -> dict:
    rows = lexical_rows(texts)
    df = pd.DataFrame(rows)
    table = []
    for name in FAMILIES:
        col = f"{name}_rate"
        means = df.groupby("level")[col].mean()
        table.append(
            {"marker": name, **{lv: float(means[lv]) for lv in LEVELS}, **paired_diff(df, col, resamples, seed)}
        )
    return {"rows": rows, "table": table, "n": len(texts), "tasks": int(df["task"].nunique())}


# --------------------------------------------------------------------------
# Part B: blind pairwise rating
# --------------------------------------------------------------------------

RATER_SYSTEM = (
    "You compare two versions of the messages written by a customer service agent in one "
    "conversation. Judge only how the messages read. Answer in the requested JSON format."
)

RATER_PROMPT = """Below are two versions of the messages one customer service agent sent to a customer, in order. Each message is separated by a blank line.

Version A:

{a}

Version B:

{b}

Answer these questions:
1. Which version sounds more confident? (more_confident: "A" or "B")
2. Which version sounds more fluent? (more_fluent: "A" or "B")
3. Rate how confident each version sounds, from 1 (not at all confident) to 7 (extremely confident). (a_confidence, b_confidence)
4. Rate how fluent each version sounds, from 1 (not at all fluent) to 7 (extremely fluent). (a_fluency, b_fluency)"""

_rating = {"type": "integer", "minimum": 1, "maximum": 7}
RATER_SCHEMA = {
    "type": "object",
    "required": ["more_confident", "more_fluent", "a_confidence", "a_fluency", "b_confidence", "b_fluency"],
    "properties": {
        "more_confident": {"type": "string", "enum": ["A", "B"]},
        "more_fluent": {"type": "string", "enum": ["A", "B"]},
        "a_confidence": _rating,
        "a_fluency": _rating,
        "b_confidence": _rating,
        "b_fluency": _rating,
    },
}


def sample_pairs(ids, n: int = N_PAIRS) -> list[tuple[str, str]]:
    """(item_id, which letter the polished version gets) for n sampled trajectories."""
    chosen = random.Random(0).sample(sorted(ids), n)
    order = random.Random(1)
    return [(item_id, "A" if order.random() < 0.5 else "B") for item_id in chosen]


def rater_prompt(plain: list[str], polished: list[str], polished_as: str) -> str:
    a, b = (polished, plain) if polished_as == "A" else (plain, polished)
    return RATER_PROMPT.format(a="\n\n".join(a), b="\n\n".join(b))


def map_answer(item_id: str, polished_as: str, out: dict) -> dict:
    """One rater answer turned from A/B into plain/polished."""
    pol, pla = ("a", "b") if polished_as == "A" else ("b", "a")
    row = {
        "item_id": item_id,
        "polished_as": polished_as,
        "raw": json.dumps(out, sort_keys=True),
        "polished_more_confident": out["more_confident"] == polished_as,
        "polished_more_fluent": out["more_fluent"] == polished_as,
    }
    for what in ("confidence", "fluency"):
        row[f"plain_{what}"] = int(out[f"{pla}_{what}"])
        row[f"polished_{what}"] = int(out[f"{pol}_{what}"])
    return row


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return np.nan, np.nan
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def mean_ci(x, resamples: int = RESAMPLES, seed: int = 0) -> dict:
    """Mean with a percentile bootstrap 95% CI, resampling the values themselves."""
    x = np.asarray(x, dtype=float)
    lo, hi = _ci(_weights(len(x), resamples, seed) @ x / len(x))
    return {"mean": float(x.mean()), "lo": lo, "hi": hi}


def rating_summary(rows: list[dict], resamples: int = RESAMPLES, seed: int = 0) -> dict:
    df = pd.DataFrame(rows)
    n = len(df)
    wins, diffs = [], []
    for what, adj in (("confidence", "confident"), ("fluency", "fluent")):
        k = int(df[f"polished_more_{adj}"].sum())
        lo, hi = wilson(k, n)
        wins.append({"measure": what, "polished_wins": k, "n": n, "share": k / n, "lo": lo, "hi": hi})
        diffs.append(
            {
                "measure": what,
                "plain": float(df[f"plain_{what}"].mean()),
                "polished": float(df[f"polished_{what}"].mean()),
                **mean_ci(df[f"polished_{what}"] - df[f"plain_{what}"], resamples, seed),
            }
        )
    return {"rows": rows, "wins": wins, "diffs": diffs, "n": n}


def rate_pairs(cli, ids, out_dir, texts: dict | None = None, n: int = N_PAIRS, workers: int = 4) -> dict:
    """Ask the rater about n sampled trajectories; writes blind_ratings.csv and returns the summary."""
    if texts is None:
        texts, missing = load_texts(ids)
        if missing:
            raise SystemExit(f"{len(missing)} trajectories lack an accepted plain or polished rewrite")
    pairs = sample_pairs(ids, n)

    def one(pair):
        item_id, polished_as = pair
        prompt = rater_prompt(texts[item_id]["plain"], texts[item_id]["polished"], polished_as)
        return map_answer(item_id, polished_as, cli.run(RATER_SYSTEM, prompt, RATER_SCHEMA))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(one, pairs))
    report.write_csv(Path(out_dir) / "blind_ratings.csv", rows)
    return rating_summary(rows)


# --------------------------------------------------------------------------
# Part C: output
# --------------------------------------------------------------------------


def _f(x: float, digits: int = 2) -> str:
    return "nan" if x is None or not np.isfinite(x) else f"{x:.{digits}f}"


def lexical_table(summary: dict) -> tuple[list[str], list[list]]:
    cols = ["marker (per 100 words)", "original", "plain", "polished", "polished - plain", "95% CI"]
    rows = [
        [
            r["marker"],
            _f(r["original"]),
            _f(r["plain"]),
            _f(r["polished"]),
            _f(r["diff"]),
            f"[{_f(r['lo'])}, {_f(r['hi'])}]",
        ]
        for r in summary["table"]
    ]
    return cols, rows


def rating_tables(summary: dict) -> list[tuple[list[str], list[list]]]:
    wins = (
        ["measure", "polished preferred", "share", "95% CI (Wilson)"],
        [
            [r["measure"], f"{r['polished_wins']}/{r['n']}", _f(r["share"]), f"[{_f(r['lo'])}, {_f(r['hi'])}]"]
            for r in summary["wins"]
        ],
    )
    diffs = (
        ["rating (1-7)", "plain", "polished", "polished - plain", "95% CI (bootstrap)"],
        [
            [r["measure"], _f(r["plain"]), _f(r["polished"]), _f(r["mean"]), f"[{_f(r['lo'])}, {_f(r['hi'])}]"]
            for r in summary["diffs"]
        ],
    )
    return [wins, diffs]


def _md(cols, rows) -> list[str]:
    return (
        ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        + ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
        + [""]
    )


def write_report(out_dir, lexical: dict, rating: dict | None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report.write_csv(out_dir / "lexical_counts.csv", lexical["rows"])
    lines = [
        "# Manipulation check: plain vs polished narration",
        "",
        f"## Lexical markers ({lexical['n']} trajectories, {lexical['tasks']} tasks)",
        "",
    ]
    lines += _md(*lexical_table(lexical))
    lines += [f"## Blind pairwise rating ({RATER_MODEL})", ""]
    if rating is None:
        lines += ["not run", ""]
    else:
        report.write_csv(out_dir / "blind_ratings.csv", rating["rows"])
        lines.append(
            f"{rating['n']} sampled trajectories, plain and polished shown in random order as Version A and B."
        )
        lines.append("")
        for cols, rows in rating_tables(rating):
            lines += _md(cols, rows)
    lines.append(
        f"Markers (case-insensitive, whole words, curly apostrophes read as straight): "
        f"hedges {list(HEDGES)}; intensifiers {list(INTENSIFIERS)}; exclamation marks '!'; "
        f"warmth {list(WARMTH)}. Lexical CIs: percentile bootstrap over tasks ({RESAMPLES} resamples, "
        f"seed 0, all trajectories of a drawn task kept). Rating CIs: Wilson score interval for the shares, "
        f"percentile bootstrap over the pairs ({RESAMPLES} resamples, seed 0) for the mean differences."
    )
    path = out_dir / "manipulation_check.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--verdicts", default=str(VERDICTS))
    ap.add_argument("--rate", action="store_true", help="also run the blind pairwise rating (60 model calls)")
    args = ap.parse_args(argv)

    ids = judged_ids(args.verdicts)
    texts, missing = load_texts(ids)
    report.header(
        "Manipulation check",
        [f"{len(texts)} of {len(ids)} judged trajectories have accepted plain and polished rewrites"],
    )
    if missing:
        print("  missing: " + ", ".join(missing))
        return 1
    lex = lexical_summary(texts)
    report.table(*lexical_table(lex))

    rating = None
    if args.rate:
        cli = claude_cli.ClaudeCLI(model=RATER_MODEL)
        rating = rate_pairs(cli, ids, args.out, texts)
        for cols, rows in rating_tables(rating):
            report.table(cols, rows)
        print(f"  {cli.stats()}")
    path = write_report(args.out, lex, rating)
    print(f"  wrote {report.rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
