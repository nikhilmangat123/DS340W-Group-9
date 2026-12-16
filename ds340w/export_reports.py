#!/usr/bin/env python3
"""Copy the evidence a reader needs from results/ (git-ignored) into reports/ (tracked).

Only finished tables, figures and verdicts are copied; no cache, no log. Also
writes reports/pilot/rewrite_sample.md: the narration of 10 pilot trajectories
at all four levels, so the manipulation can be read without running anything.
reports/STATUS.md is edited by hand and is not touched here.

    python ds340w/export_reports.py

Shared infrastructure: run after any of the studies to refresh reports/.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic, experiment_data, manipulation, report  # noqa: E402
from ds340w.pipeline import spans  # noqa: E402

RESULTS = report.RESULTS_DIR
REPORTS = agentic.REPO_ROOT / "reports"
EXP = RESULTS / "experiment"
LEVELS = ("original", "paraphrase", "plain", "polished")
SAMPLE_PAIRS = 5  # 5 pilot pairs = 10 trajectories, one pass and one fail each, all 4 model x domain cells

# reports/<to> <- results/<from>
FILES = {
    "verification/leaderboard.csv": "verification/leaderboard.csv",
    "verification/replay_summary.csv": "verification/replay_summary.csv",
    "verification/replay_mismatches.csv": "verification/replay_mismatches.csv",
    **{
        f"study1/{n}": f"experiment/full/{n}"
        for n in (
            "main_table.md",
            "main_table.csv",
            "deltas.md",
            "mcnemar.csv",
            "regression.txt",
            "breakdown_domain.csv",
            "breakdown_model.csv",
            "confidence_check.md",
            "rewrite_pass_rates.txt",
            "fault_judge_on_successes.csv",
            "fig_detection_gpt4o.png",
            "fig_detection_gpt4o_mini.png",
            "fig_answer_only_gpt4o_mini.png",
            "verdicts.csv",
        )
    },
    **{
        f"study2/{n}": f"experiment/study2/{n}"
        for n in (
            "comparison_table.md",
            "comparison_table.csv",
            "paired_differences.md",
            "mcnemar.csv",
            "failure_type_table.md",
            "manipulation_check.md",
            "required_outputs_split.md",
            "fig_study2_ba.png",
            "verdicts.csv",
            "failure_types.csv",
            "blind_ratings.csv",
        )
    },
    "study2/cue_verdicts.csv": "experiment/study2/cue/verdicts.csv",
    "pilot/rewrite_review.md": "experiment/pilot/rewrite_review.md",
}


def rewrite_sample(n_pairs: int = SAMPLE_PAIRS) -> tuple[str, list[dict]]:
    kept, _ = experiment_data.select_pairs()
    pilot = experiment_data.pilot_pairs(kept)
    # one pair from each agent model x domain first, then the next pilot pairs in order
    first = {}
    for p in pilot:
        first.setdefault((p.model, p.domain), p)
    pairs = list(first.values())
    pairs += [p for p in pilot if p not in pairs][: max(0, n_pairs - len(pairs))]
    pairs = pairs[:n_pairs]
    ids = [f"{p.model}/{p.domain}/{p.task_id}/{t}" for p in pairs for t in (p.pass_trial, p.fail_trial)]
    lines = [
        "# Rewrite sample: 10 pilot trajectories at all four levels",
        "",
        "The agent's own messages (narration spans) only; customer messages, tool calls and tool results "
        "are identical at every level and are not shown. Accepted rewrites from prompt rewrite_v2.",
        "",
    ]
    records = []
    for item_id in ids:
        model, domain, task, trial = item_id.split("/")
        run = agentic.get_tau_run(model, domain, int(task), int(trial))
        orig = spans.narration_text(run["traj"])
        texts = {"original": orig}
        for level in LEVELS[1:]:
            path = manipulation.cache_file(item_id, orig, level)
            rec = json.loads(path.read_text()) if path.exists() else {}
            texts[level] = rec.get("spans") if rec.get("status") == "ok" else None
        outcome = "pass" if run["reward"] == 1 else "fail"
        records.append({"item_id": item_id, "outcome": outcome, **texts})
        lines += [f"## {item_id} ({outcome}, {len(orig)} spans)", ""]
        for k in range(len(orig)):
            lines += [f"### span {k + 1}", ""]
            for level in LEVELS:
                text = texts[level][k] if texts[level] else "(no accepted rewrite)"
                lines += [f"**{level}**", "", "> " + text.replace("\n", "\n> "), ""]
    return "\n".join(lines), records


def main() -> int:
    missing = [src for src in FILES.values() if not (RESULTS / src).is_file()]
    if missing:
        print("missing in results/: " + ", ".join(missing))
        return 1
    for to, src in FILES.items():
        (REPORTS / to).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RESULTS / src, REPORTS / to)
    text, records = rewrite_sample()
    (REPORTS / "pilot" / "rewrite_sample.md").write_text(text)
    (REPORTS / "pilot" / "rewrite_sample.json").write_text(json.dumps(records, indent=1, ensure_ascii=False))
    print(f"  copied {len(FILES)} files and wrote the rewrite sample to {report.rel(REPORTS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
