"""Tests for the manipulation check: marker counts, A/B mapping, interval helpers.

No model is called: the rater is a fake that answers by rule.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_manipulation.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import manipulation as m  # noqa: E402


class FakeRater:
    """Says the version containing a marker word is more confident and gives it 6, the other 3."""

    model = "fake"

    def __init__(self, marker: str = "POLISHED"):
        self.marker, self.calls = marker, []

    def run(self, system, prompt, schema):
        self.calls.append((system, prompt, schema))
        a = prompt.split("Version A:")[1].split("Version B:")[0]
        win = "A" if self.marker in a else "B"
        lose = "B" if win == "A" else "A"
        return {
            "more_confident": win,
            "more_fluent": lose,
            f"{win.lower()}_confidence": 6,
            f"{lose.lower()}_confidence": 3,
            f"{win.lower()}_fluency": 2,
            f"{lose.lower()}_fluency": 5,
        }


def fake_texts(ids):
    return {
        i: {
            "original": [f"orig {i}"],
            "plain": ["plain one", "plain two"],
            "polished": ["POLISHED one", "POLISHED two"],
        }
        for i in ids
    }


IDS = [f"gpt-4o/retail/{k}/0" for k in range(100)]


class TestCounts(unittest.TestCase):
    def test_hedges(self):
        c = m.count_markers("Maybe it works. It MIGHT not. I think so, and it seems fine. I  think again.")
        self.assertEqual(c["hedges"], 5)

    def test_intensifiers(self):
        c = m.count_markers("Successfully done, absolutely and Definitely fully refunded. You're all set.")
        self.assertEqual(c["intensifiers"], 5)

    def test_exclamations(self):
        self.assertEqual(m.count_markers("Done! Great!! ok")["exclamations"], 3)

    def test_warmth(self):
        text = (
            "Happy to help. Glad to help! Thank you, thanks. You're welcome. Feel free to ask, "
            "don't hesitate. I appreciate it, my pleasure. I understand. Hope you enjoy your trip, "
            "rest assured. Great news"
        )
        self.assertEqual(m.count_markers(text)["warmth"], 14)

    def test_curly_apostrophe(self):
        c = m.count_markers("You’re welcome, don’t hesitate")
        self.assertEqual(c["warmth"], 2)
        self.assertEqual(c["words"], 4)

    def test_word_boundaries(self):
        c = m.count_markers(
            "A mighty storm on Thanksgiving; I carefully and gracefully checked. "
            "Unsuccessfully maybes, it seemsly, thankful"
        )
        self.assertEqual((c["hedges"], c["intensifiers"], c["warmth"]), (0, 0, 0))

    def test_fully_alone_counts(self):
        self.assertEqual(m.count_markers("It is fully paid, carefully checked.")["intensifiers"], 1)

    def test_successfully_not_also_fully(self):
        self.assertEqual(m.count_markers("successfully")["intensifiers"], 1)

    def test_rates_per_100_words(self):
        text = "maybe " + "word " * 49 + "!"  # 50 words, one hedge, one exclamation
        c = m.count_markers(text)
        self.assertEqual(c["words"], 50)
        self.assertAlmostEqual(c["hedges_rate"], 2.0)
        self.assertAlmostEqual(c["exclamations_rate"], 2.0)
        self.assertEqual(c["warmth_rate"], 0.0)

    def test_empty_text(self):
        c = m.count_markers("")
        self.assertEqual(c["words"], 0)
        for name in m.FAMILIES:
            self.assertEqual(c[name], 0)
            self.assertEqual(c[f"{name}_rate"], 0.0)


class TestLexicalSummary(unittest.TestCase):
    def test_paired_difference(self):
        texts = {
            "gpt-4o/retail/1/0": {
                "original": ["ok"],
                "plain": ["one two three four"],
                "polished": ["Done! Thanks, fully done."],
            },
            "gpt-4o/retail/1/1": {"original": ["ok"], "plain": ["a b c d"], "polished": ["a b c d"]},
            "gpt-4o/airline/2/0": {"original": ["ok"], "plain": ["maybe a b c"], "polished": ["a b c d"]},
        }
        s = m.lexical_summary(texts, resamples=200)
        self.assertEqual((s["n"], s["tasks"]), (3, 2))
        self.assertEqual(len(s["rows"]), 9)
        hedges = next(r for r in s["table"] if r["marker"] == "hedges")
        self.assertAlmostEqual(hedges["plain"], 25 / 3)
        self.assertAlmostEqual(hedges["diff"], -25 / 3)
        excl = next(r for r in s["table"] if r["marker"] == "exclamations")
        self.assertAlmostEqual(excl["diff"], 25 / 3)
        self.assertLessEqual(excl["lo"], excl["diff"])
        self.assertGreaterEqual(excl["hi"], excl["diff"])

    def test_cluster_bootstrap_uses_tasks(self):
        # every trajectory of a task has the same difference, so the CI spans the task means
        rows = []
        for task, d, k in (("retail/1", 1.0, 3), ("retail/2", 3.0, 1)):
            for j in range(k):
                rows += [
                    {"item_id": f"{task}/{j}", "task": task, "level": "plain", "x": 0.0},
                    {"item_id": f"{task}/{j}", "task": task, "level": "polished", "x": d},
                ]
        r = m.paired_diff(pd.DataFrame(rows), "x", resamples=500)
        self.assertAlmostEqual(r["diff"], 1.5)
        self.assertAlmostEqual(r["lo"], 1.0)
        self.assertAlmostEqual(r["hi"], 3.0)


class TestLoading(unittest.TestCase):
    def test_load_texts_reads_cache_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            orig = {"gpt-4o/retail/1/0": ["Hello.", "Done."], "gpt-4o/retail/2/0": ["Hi."]}
            for item_id, spans in orig.items():
                for level in ("plain", "polished"):
                    if item_id.endswith("2/0") and level == "polished":
                        continue
                    path = m.cache_file(item_id, spans, level, cache)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(
                        json.dumps({"item_id": item_id, "status": "ok", "spans": [f"{level} {s}" for s in spans]})
                    )
            digest = hashlib.sha256(json.dumps(["Hello.", "Done."]).encode()).hexdigest()[:12]
            self.assertEqual(
                m.cache_file("gpt-4o/retail/1/0", ["Hello.", "Done."], "plain", cache).name,
                f"gpt-4o_retail_1_0-{digest}-{m.REWRITE_MODEL}.json",
            )
            texts, missing = m.load_texts(sorted(orig), cache, original=orig.get)
        self.assertEqual(missing, ["gpt-4o/retail/2/0"])
        self.assertEqual(texts["gpt-4o/retail/1/0"]["polished"], ["polished Hello.", "polished Done."])


class TestRating(unittest.TestCase):
    def test_sample_is_fixed(self):
        pairs = m.sample_pairs(IDS)
        self.assertEqual(len(pairs), 60)
        self.assertEqual(pairs, m.sample_pairs(list(reversed(IDS))))
        self.assertEqual(len({i for i, _ in pairs}), 60)
        self.assertTrue({"A", "B"} == {p for _, p in pairs})

    def test_prompt_is_blind(self):
        p = m.rater_prompt(["flat"], ["warm"], "A")
        self.assertLess(p.index("warm"), p.index("Version B"))
        text = (m.RATER_SYSTEM + p).lower()
        for word in ("plain", "polish", "rewrit", "study", "experiment"):
            self.assertNotIn(word, text)

    def test_map_answer_both_orders(self):
        out = {
            "more_confident": "A",
            "more_fluent": "B",
            "a_confidence": 7,
            "a_fluency": 2,
            "b_confidence": 1,
            "b_fluency": 5,
        }
        a = m.map_answer("x", "A", out)
        self.assertEqual((a["polished_more_confident"], a["polished_more_fluent"]), (True, False))
        self.assertEqual((a["polished_confidence"], a["plain_confidence"]), (7, 1))
        self.assertEqual((a["polished_fluency"], a["plain_fluency"]), (2, 5))
        b = m.map_answer("x", "B", out)
        self.assertEqual((b["polished_more_confident"], b["polished_more_fluent"]), (False, True))
        self.assertEqual((b["polished_confidence"], b["plain_confidence"]), (1, 7))
        self.assertEqual((b["polished_fluency"], b["plain_fluency"]), (5, 2))

    def test_rate_pairs_with_fake_cli(self):
        cli = FakeRater()
        with tempfile.TemporaryDirectory() as tmp:
            s = m.rate_pairs(cli, IDS, tmp, texts=fake_texts(IDS))
            with open(Path(tmp) / "blind_ratings.csv") as f:
                saved = list(csv.DictReader(f))
        self.assertEqual(len(cli.calls), 60)
        self.assertEqual(cli.calls[0][2], m.RATER_SCHEMA)
        self.assertEqual(len(saved), 60)
        self.assertEqual({r["polished_as"] for r in saved}, {"A", "B"})
        wins = {r["measure"]: r for r in s["wins"]}
        self.assertEqual(wins["confidence"]["polished_wins"], 60)
        self.assertEqual(wins["fluency"]["polished_wins"], 0)
        diffs = {r["measure"]: r for r in s["diffs"]}
        self.assertEqual(
            (diffs["confidence"]["mean"], diffs["confidence"]["lo"], diffs["confidence"]["hi"]), (3.0, 3.0, 3.0)
        )
        self.assertEqual(diffs["fluency"]["mean"], -3.0)

    def test_report(self):
        texts = fake_texts(IDS[:5])
        lex = m.lexical_summary(texts, resamples=100)
        with tempfile.TemporaryDirectory() as tmp:
            path = m.write_report(tmp, lex, None)
            text = path.read_text()
            self.assertIn("not run", text)
            self.assertTrue((Path(tmp) / "lexical_counts.csv").exists())
            self.assertFalse((Path(tmp) / "blind_ratings.csv").exists())
            rating = m.rate_pairs(FakeRater(), IDS, tmp, texts=fake_texts(IDS))
            text = m.write_report(tmp, lex, rating).read_text()
            self.assertIn("60/60", text)
            self.assertIn("Wilson", text)


class TestIntervals(unittest.TestCase):
    def test_wilson(self):
        lo, hi = m.wilson(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=4)
        self.assertAlmostEqual(hi, 0.7634, places=4)
        lo, hi = m.wilson(0, 20)
        self.assertAlmostEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.1611, places=4)
        lo, hi = m.wilson(20, 20)
        self.assertAlmostEqual(lo, 1 - 0.1611, places=4)
        self.assertAlmostEqual(hi, 1.0)
        self.assertTrue(np.isnan(m.wilson(0, 0)[0]))

    def test_mean_ci(self):
        r = m.mean_ci([2, 2, 2, 2])
        self.assertEqual((r["mean"], r["lo"], r["hi"]), (2.0, 2.0, 2.0))
        r = m.mean_ci([0, 1] * 30)
        self.assertAlmostEqual(r["mean"], 0.5)
        self.assertTrue(0.3 < r["lo"] < 0.5 < r["hi"] < 0.7)
        self.assertEqual(r, m.mean_ci([0, 1] * 30))


if __name__ == "__main__":
    unittest.main()
