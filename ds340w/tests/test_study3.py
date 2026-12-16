"""Tests for the Study 3 detectors: the group split, the feature views, the threshold and the leakage check.

No model is downloaded: model A runs on tiny made-up texts.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_study3.py
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic, detector  # noqa: E402
from ds340w.pipeline import spans  # noqa: E402
from ds340w.tests.test_study2 import SECRET, sonnet_traj  # noqa: E402

TOOL_SECRET = '{"status": "cancelled"}'


def toy_data(n_groups=20, per_group=4, seed=0):
    # success runs say "done", failed runs say "sorry"; groups are tasks
    rng = np.random.default_rng(seed)
    texts, y, groups = [], [], []
    for g in range(n_groups):
        for k in range(per_group):
            ok = int(rng.random() < 0.5)
            word = "done" if ok else "sorry"
            texts.append(f"task{g} customer asks {word} {rng.choice(['a', 'b', 'c'])} filler text")
            y.append(ok)
            groups.append(f"retail/{g}")
    return np.array(texts, dtype=object), np.array(y), np.array(groups)


class SplitTest(unittest.TestCase):
    def test_no_task_in_train_and_test(self):
        meta = detector.load_runs()
        groups = meta["group"].to_numpy()
        folds = detector.outer_folds(groups)
        self.assertEqual(len(folds), detector.OUTER)
        seen = np.zeros(len(groups), dtype=int)
        for train, test in folds:
            self.assertFalse(set(groups[train]) & set(groups[test]))
            seen[test] += 1
        self.assertTrue((seen == 1).all())  # every run is scored exactly once

    def test_inner_split_stays_in_training_fold(self):
        texts, y, groups = toy_data()
        train, test = detector.outer_folds(groups)[0]
        seen = []
        real = detector.make_pipe

        def spy(kind, C):
            pipe = real(kind, C)
            fit = pipe.fit

            def fit_and_record(X, yy):
                seen.append(set(X))
                return fit(X, yy)

            pipe.fit = fit_and_record
            return pipe

        with mock.patch.object(detector, "make_pipe", spy):
            detector.fit_predict("tfidf", texts, y, groups, train, test)
        test_texts = set(texts[test])
        self.assertTrue(seen)
        self.assertTrue(all(not (s & test_texts) for s in seen))


class ViewTest(unittest.TestCase):
    def test_hand_made_views(self):
        t = sonnet_traj()
        narration = detector.view_text(t, "narration")
        structure = detector.view_text(t, "structure")
        full = detector.view_text(t, "full")
        self.assertIn(SECRET, narration)
        for marker in ("CUSTOMER:", "AGENT TOOL CALL", "TOOL RESULT", TOOL_SECRET, "Please cancel", "policy"):
            self.assertNotIn(marker, narration)
        self.assertNotIn(SECRET, structure)
        self.assertNotIn("I will cancel it now", structure)
        self.assertIn(TOOL_SECRET, structure)
        self.assertIn("cancel_pending_order", structure)
        self.assertIn(SECRET, full)
        self.assertNotIn("policy", full)  # the system message is never rendered

    def test_saved_runs(self):
        for r in agentic.load_tau_runs("gpt-4o", "retail")[:40]:
            narration = detector.view_text(r["traj"], "narration")
            structure = detector.view_text(r["traj"], "structure")
            self.assertEqual(narration, "\n".join(spans.narration_text(r["traj"])))
            for marker in ("CUSTOMER:", "AGENT TOOL CALL", "TOOL RESULT"):
                self.assertNotIn(marker, narration)
            other = "\n".join(str(m.get("content")) for m in r["traj"] if m.get("role") in ("user", "tool"))
            for s in spans.narration_text(r["traj"]):
                if len(s) >= 40 and s not in other:
                    self.assertNotIn(s, structure)


class ThresholdTest(unittest.TestCase):
    def test_best_threshold(self):
        y = np.array([0, 0, 1, 1])
        self.assertEqual(detector.best_threshold(y, [0.1, 0.2, 0.8, 0.9]), 0.8)
        self.assertEqual(detector.best_threshold([0, 1, 0, 1], [0.1, 0.4, 0.5, 0.9]), 0.4)

    def test_test_labels_never_used(self):
        texts, y, groups = toy_data()
        train, test = detector.outer_folds(groups)[0]
        a = detector.fit_predict("tfidf", texts, y, groups, train, test)
        flipped = y.copy()
        flipped[test] = 1 - flipped[test]
        b = detector.fit_predict("tfidf", texts, flipped, groups, train, test)
        self.assertEqual((a["C"], a["threshold"]), (b["C"], b["threshold"]))
        self.assertTrue(np.allclose(a["scores"], b["scores"]))

    def test_threshold_comes_from_training_scores(self):
        texts, y, groups = toy_data()
        train, test = detector.outer_folds(groups)[0]
        calls = []
        real = detector.best_threshold

        def spy(yy, scores):
            calls.append(len(yy))
            return real(yy, scores)

        with mock.patch.object(detector, "best_threshold", spy):
            detector.fit_predict("tfidf", texts, y, groups, train, test)
        self.assertEqual(calls, [len(train)])


class LeakageTest(unittest.TestCase):
    def test_saved_runs_are_clean(self):
        for r in agentic.load_tau_runs()[::40]:
            texts = {v: detector.view_text(r["traj"], v) for v in detector.VIEWS}
            self.assertEqual(detector.leakage(r, texts), [])

    def test_catches_instruction_and_actions(self):
        # a task with expected actions (task 57's correct outcome is no action at all)
        r = copy.deepcopy(agentic.get_tau_run("claude-3.5-sonnet", "retail", 1, 0))
        self.assertTrue(r["info"]["task"]["actions"])
        texts = {v: detector.view_text(r["traj"], v) for v in detector.VIEWS}
        self.assertEqual(detector.leakage(r, texts), [])
        texts["full"] += "\n" + r["info"]["task"]["instruction"]
        texts["structure"] += "\nreward_info"
        import json

        texts["narration"] += json.dumps(r["info"]["task"]["actions"])
        found = detector.leakage(r, texts)
        self.assertEqual(len(found), 3)


if __name__ == "__main__":
    unittest.main()
