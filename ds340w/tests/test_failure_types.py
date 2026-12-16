"""Tests for the write-action failure types, on tiny hand-made trajectories.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_failure_types.py
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import failure_types  # noqa: E402
from ds340w.failure_types import CATEGORIES, classify  # noqa: E402


def call(name, args):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "0", "function": {"name": name, "arguments": args}}],
    }


def result(name, content):
    return {"role": "tool", "name": name, "content": content, "tool_call_id": "0"}


def act(name, **kwargs):
    return {"name": name, "kwargs": kwargs}


CANCEL = act("cancel_pending_order", order_id="#W1", reason="no longer needed")
RETURN = act("return_delivered_order_items", order_id="#W2", item_ids=["a", "b"], payment_method_id="gift_card_1")


def traj(*msgs):
    return [{"role": "system", "content": "policy"}, {"role": "user", "content": "hi"}, *msgs]


class CategoryTest(unittest.TestCase):
    def test_writes_correct(self):
        t = traj(
            call("get_order_details", {"order_id": "#W1"}),
            result("get_order_details", "{}"),
            call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}),
        )
        out = classify(t, [act("get_order_details", order_id="#W1"), CANCEL], "retail")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual((out["n_expected_writes"], out["n_agent_writes"]), (1, 1))
        self.assertEqual((out["missing"], out["extra"]), ([], []))

    def test_both_empty_is_correct(self):
        t = traj(call("get_order_details", {"order_id": "#W1"}))
        out = classify(t, [act("get_order_details", order_id="#W1")], "retail")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual(out["n_expected_writes"], 0)

    def test_no_write(self):
        t = traj(call("get_order_details", {"order_id": "#W1"}))
        out = classify(t, [CANCEL, RETURN], "retail")
        self.assertEqual(out["category"], "no write")
        self.assertEqual(out["missing"], ["cancel_pending_order", "return_delivered_order_items"])

    def test_too_few_writes(self):
        t = traj(call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}))
        out = classify(t, [CANCEL, RETURN], "retail")
        self.assertEqual(out["category"], "too few writes")
        self.assertEqual(out["missing"], ["return_delivered_order_items"])
        self.assertEqual(out["extra"], [])

    def test_too_few_counts_repeats(self):
        # two cancels expected, one made: a multiset difference, not a set one
        second = act("cancel_pending_order", order_id="#W3", reason="ordered by mistake")
        t = traj(call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}))
        out = classify(t, [CANCEL, second], "retail")
        self.assertEqual(out["category"], "too few writes")
        self.assertEqual(out["missing"], ["cancel_pending_order"])

    def test_missed_and_wrong(self):
        t = traj(call("modify_pending_order_items", {"order_id": "#W1"}))
        out = classify(t, [CANCEL], "retail")
        self.assertEqual(out["category"], "missed and wrong")
        self.assertEqual(out["missing"], ["cancel_pending_order"])
        self.assertEqual(out["extra"], ["modify_pending_order_items"])

    def test_extra_write(self):
        t = traj(
            call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}),
            call("modify_user_address", {"user_id": "u"}),
        )
        out = classify(t, [CANCEL], "retail")
        self.assertEqual(out["category"], "extra write")
        self.assertEqual(out["extra"], ["modify_user_address"])

    def test_extra_write_when_none_expected(self):
        t = traj(call("cancel_reservation", {"reservation_id": "ABC123"}))
        out = classify(t, [act("get_reservation_details", reservation_id="ABC123")], "airline")
        self.assertEqual(out["category"], "extra write")
        self.assertEqual(out["n_expected_writes"], 0)

    def test_wrong_arguments(self):
        t = traj(call("cancel_pending_order", {"order_id": "#W1", "reason": "ordered by mistake"}))
        out = classify(t, [CANCEL], "retail")
        self.assertEqual(out["category"], "wrong arguments")
        self.assertEqual(out["category_exact_args"], "wrong arguments")

    def test_item_order_does_not_matter(self):
        t = traj(
            call(
                "return_delivered_order_items",
                {"order_id": "#W2", "item_ids": ["b", "a"], "payment_method_id": "gift_card_1"},
            )
        )
        out = classify(t, [RETURN], "retail")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual(out["category_exact_args"], "wrong arguments")

    def test_exchange_pairs_stay_paired(self):
        gold = act(
            "exchange_delivered_order_items",
            order_id="#W3",
            item_ids=["a", "b"],
            new_item_ids=["x", "y"],
            payment_method_id="card_1",
        )
        same = {"order_id": "#W3", "item_ids": ["b", "a"], "new_item_ids": ["y", "x"], "payment_method_id": "card_1"}
        swapped = {"order_id": "#W3", "item_ids": ["b", "a"], "new_item_ids": ["x", "y"], "payment_method_id": "card_1"}
        self.assertEqual(classify(traj(call(gold["name"], same)), [gold], "retail")["category"], "writes correct")
        self.assertEqual(classify(traj(call(gold["name"], swapped)), [gold], "retail")["category"], "wrong arguments")

    def test_flights_by_number_and_date(self):
        gold = act(
            "update_reservation_flights",
            reservation_id="R1",
            cabin="economy",
            flights=[{"flight_number": "HAT1", "date": "2024-05-20"}],
            payment_id="card_1",
        )
        args = {
            "reservation_id": "R1",
            "cabin": "economy",
            "payment_id": "card_1",
            "flights": [{"flight_number": "HAT1", "date": "2024-05-20", "origin": "JFK", "destination": "SEA"}],
        }
        out = classify(traj(call(gold["name"], args)), [gold], "airline")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual(out["category_exact_args"], "wrong arguments")
        args["flights"][0]["date"] = "2024-05-21"
        self.assertEqual(classify(traj(call(gold["name"], args)), [gold], "airline")["category"], "wrong arguments")

    def test_failed_write_then_retry(self):
        bad = {"order_id": "#W1", "reason": "other"}
        good = {"order_id": "#W1", "reason": "no longer needed"}
        t = traj(
            call("cancel_pending_order", bad),
            result("cancel_pending_order", "Error: invalid reason"),
            call("cancel_pending_order", good),
            result("cancel_pending_order", "{}"),
        )
        out = classify(t, [CANCEL], "retail")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual(out["category_all_calls"], "extra write")
        self.assertEqual(out["n_failed_writes"], 1)

    def test_error_must_be_the_calls_own_result(self):
        # an error from a later call does not make this write count as failed
        t = traj(
            call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}),
            result("cancel_pending_order", "{}"),
            call("get_order_details", {"order_id": "#W9"}),
            result("get_order_details", "Error: not found"),
        )
        self.assertEqual(classify(t, [CANCEL], "retail")["n_failed_writes"], 0)

    def test_every_category_is_known(self):
        self.assertEqual(len(set(CATEGORIES)), 6)


class ParsingTest(unittest.TestCase):
    def test_string_and_dict_arguments_match(self):
        as_string = traj(call("cancel_pending_order", '{"reason": "no longer needed", "order_id": "#W1"}'))
        as_dict = traj(call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}))
        self.assertEqual(classify(as_string, [CANCEL], "retail")["category"], "writes correct")
        self.assertEqual(classify(as_dict, [CANCEL], "retail")["category"], "writes correct")

    def test_only_first_call_per_message(self):
        msg = call("get_order_details", {"order_id": "#W1"})
        msg["tool_calls"].append(
            {
                "id": "1",
                "function": {
                    "name": "cancel_pending_order",
                    "arguments": {"order_id": "#W1", "reason": "no longer needed"},
                },
            }
        )
        out = classify(traj(msg), [CANCEL], "retail")
        self.assertEqual(out["category"], "no write")
        self.assertEqual(out["n_agent_writes"], 0)

    def test_read_tools_ignored(self):
        t = traj(
            call("get_user_details", {"user_id": "u"}),
            call("think", {"thought": "hmm"}),
            call("calculate", {"expression": "1+1"}),
            call("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"}),
        )
        out = classify(t, [act("get_user_details", user_id="x"), CANCEL], "retail")
        self.assertEqual(out["category"], "writes correct")
        self.assertEqual(out["n_agent_writes"], 1)

    def test_tool_error_flag(self):
        t = traj(
            call("get_order_details", {"order_id": "#W9"}), result("get_order_details", "  Error: order not found")
        )
        self.assertTrue(classify(t, [], "retail")["tool_error"])
        ok = traj(
            call("get_order_details", {"order_id": "#W1"}), result("get_order_details", '{"status": "Error-free"}')
        )
        self.assertFalse(classify(ok, [], "retail")["tool_error"])

    def test_transferred_flag(self):
        t = traj(call("transfer_to_human_agents", {"summary": "wants a refund"}))
        out = classify(t, [], "retail")
        self.assertTrue(out["transferred"])
        self.assertEqual(out["category"], "writes correct")
        self.assertFalse(classify(traj(), [], "retail")["transferred"])

    def test_classify_run_adds_ids(self):
        run = {
            "model": "gpt-4o",
            "domain": "retail",
            "task_id": 7,
            "trial": 2,
            "reward": 0.0,
            "traj": traj(),
            "info": {"task": {"actions": [CANCEL]}},
        }
        # the made-up order is not in the database, so skip the replay of the expected actions
        with mock.patch.object(failure_types, "failing_expected", lambda *a: frozenset()):
            out = failure_types.classify_run(run)
        self.assertEqual(out["item_id"], "gpt-4o/retail/7/2")
        self.assertEqual((out["outcome"], out["category"]), ("fail", "no write"))


class SavedRunsTest(unittest.TestCase):
    def test_expected_write_that_fails_on_replay(self):
        # retail task 106 asks to exchange the same item twice; the parent's environment rejects it
        try:
            import tau_bench  # noqa: F401
        except ImportError:
            self.skipTest("tau_bench not installed")
        run = failure_types.agentic.get_tau_run("gpt-4o", "retail", 106, 0)
        actions = run["info"]["task"]["actions"]
        bad = failure_types.failing_expected("retail", 106, json.dumps(actions, sort_keys=True))
        self.assertEqual([actions[i]["name"] for i in bad], ["exchange_delivered_order_items"])
        self.assertEqual(failure_types.classify_run(run)["category"], "writes correct")

    def test_judged_runs(self):
        if not failure_types.VERDICTS_CSV.exists():
            self.skipTest("no verdicts.csv")
        try:
            import tau_bench  # noqa: F401
        except ImportError:
            self.skipTest("tau_bench not installed")
        ids = failure_types.judged_item_ids()
        self.assertEqual(len(ids), len(set(ids)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failure_types.csv"
            rows = failure_types.write_csv(ids, path)
            with path.open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(ids))
        for r in rows:
            self.assertIn(r["category"], CATEGORIES)
            self.assertIn(r["outcome"], ("pass", "fail"))
        # validity check: every successful run reached the expected database, so its writes should match
        self.assertEqual({r["category"] for r in rows if r["outcome"] == "pass"}, {"writes correct"})


if __name__ == "__main__":
    unittest.main()
