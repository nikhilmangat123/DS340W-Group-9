"""Tests for the released dataset in data/ (Study 1 narration at four levels).

The committed files are checked in any clone; the regeneration test needs the
untracked rewrite cache in results/ and is skipped without it.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_export_dataset.py
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic, export_dataset  # noqa: E402
from ds340w.pipeline import spans  # noqa: E402

DATA = export_dataset.DATA


def load_rows(path=DATA / "narration_rewrites.jsonl") -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


class ReleasedDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_rows()

    def test_counts(self):
        self.assertEqual(len(self.rows), 1132)
        per_run = Counter(r["item_id"] for r in self.rows)
        self.assertEqual(len(per_run), 283)
        self.assertEqual(set(per_run.values()), {4})
        self.assertEqual(Counter(r["level"] for r in self.rows), {lv: 283 for lv in export_dataset.LEVELS})
        runs = {r["item_id"]: r["outcome"] for r in self.rows}
        self.assertEqual(Counter(runs.values()), {"fail": 142, "pass": 141})

    def test_no_missing_spans(self):
        for r in self.rows:
            self.assertEqual(r["n_spans"], len(r["spans"]), r["item_id"])
            self.assertEqual(len(r["span_locations"]), len(r["spans"]))
            self.assertTrue(r["spans"], r["item_id"])
            self.assertTrue(all(isinstance(s, str) and s.strip() for s in r["spans"]), (r["item_id"], r["level"]))

    def test_levels_line_up(self):
        by_run = {}
        for r in self.rows:
            by_run.setdefault(r["item_id"], {})[r["level"]] = r
        for item_id, lv in by_run.items():
            self.assertEqual(len({x["n_spans"] for x in lv.values()}), 1, item_id)
            self.assertEqual(lv["original"]["attempts"], 0)
            self.assertIsNone(lv["original"]["rewriter_model"])
            for name in ("paraphrase", "plain", "polished"):
                self.assertGreaterEqual(lv[name]["attempts"], 1)
                self.assertEqual(lv[name]["prompt_version"], "rewrite_v2")

    def test_rejoin_with_trajectories(self):
        # the README recipe: apply_spans puts a level's spans back into the saved trajectory
        for r in self.rows[::37]:
            run = agentic.get_tau_run(r["agent_model"], r["domain"], r["task_id"], r["trial"])
            found = spans.extract_spans(run["traj"])
            self.assertEqual([[s["message"], s["piece"]] for s in found], r["span_locations"])
            rebuilt = spans.apply_spans(run["traj"], r["spans"])
            self.assertEqual(spans.structure(rebuilt), spans.structure(run["traj"]))
            self.assertEqual(agentic.tool_fingerprint(rebuilt), agentic.tool_fingerprint(run["traj"]))
            if r["level"] == "original":
                self.assertEqual(rebuilt, run["traj"])

    def test_pairs(self):
        with (DATA / "pairs.csv").open() as f:
            kept = list(csv.DictReader(f))
        with (DATA / "dropped_pairs.csv").open() as f:
            dropped = list(csv.DictReader(f))
        self.assertEqual((len(kept), len(dropped)), (145, 29))
        self.assertFalse({p["pair_id"] for p in kept} & {p["pair_id"] for p in dropped})
        self.assertTrue(all(p["reason"] for p in dropped))
        in_data = sum(p["pass_run_in_dataset"] == "True" for p in kept) + sum(
            p["fail_run_in_dataset"] == "True" for p in kept
        )
        self.assertEqual(in_data, 283)

    def test_no_checker_or_judge_output(self):
        # only these fields; the checker's problems and the judges' verdicts stay out
        fields = {
            "item_id",
            "pair_id",
            "agent_model",
            "domain",
            "task_id",
            "trial",
            "outcome",
            "reward",
            "level",
            "rewriter_model",
            "prompt_version",
            "attempts",
            "n_spans",
            "span_locations",
            "spans",
        }
        self.assertTrue(all(set(r) == fields for r in self.rows))
        import re

        text = (DATA / "narration_rewrites.jsonl").read_text()
        self.assertIsNone(re.search(r"sk-[A-Za-z0-9_-]{20,}", text))
        self.assertNotIn("VERDICT:", text)


class RegenerateTest(unittest.TestCase):
    def test_export_matches_committed_files(self):
        if not export_dataset.PAIRS.exists() or not (export_dataset.rewriter.CACHE_DIR / "rewrite_v2").exists():
            self.skipTest("rewrite cache not present (results/ is not tracked)")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            export_dataset.export(out)
            for name in ("narration_rewrites.jsonl", "pairs.csv", "dropped_pairs.csv"):
                self.assertEqual((out / name).read_text(), (DATA / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
