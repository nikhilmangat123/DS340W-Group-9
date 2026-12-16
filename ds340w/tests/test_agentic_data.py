"""Tests pinning the agentic data and the facts our proposal relies on.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_agentic_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic  # noqa: E402


def test_third_party_files_match_checksums():
    assert agentic.checksum_failures(agentic.TAU_DIR) == []
    assert agentic.checksum_failures(agentic.WW_DIR) == []


def test_tau_run_counts_and_trials():
    expected = {
        ("gpt-4o", "retail"): (460, 4),
        ("gpt-4o", "airline"): (200, 4),
        ("claude-3.5-sonnet", "retail"): (920, 8),
        ("claude-3.5-sonnet", "airline"): (400, 8),
    }
    for (m, d), (n, k) in expected.items():
        runs = agentic.load_tau_runs(m, d)
        assert len(runs) == n
        assert {r["reward"] for r in runs} == {0.0, 1.0}
        per_task = {}
        for r in runs:
            per_task[r["task_id"]] = per_task.get(r["task_id"], 0) + 1
        assert set(per_task.values()) == {k}


def test_mixed_tasks_and_matched_pairs():
    mixed = agentic.mixed_tasks()
    assert len(mixed) == 174
    assert sum(1 for k in mixed if k[0] == "gpt-4o") == 75
    assert sum(1 for k in mixed if k[0] == "claude-3.5-sonnet") == 99
    pairs = agentic.matched_pairs()
    assert len(pairs) == 174 and len({p.pair_id for p in pairs}) == 174
    for p in pairs[:20]:
        assert agentic.get_tau_run(p.model, p.domain, p.task_id, p.pass_trial)["reward"] == 1
        assert agentic.get_tau_run(p.model, p.domain, p.task_id, p.fail_trial)["reward"] == 0


def test_worked_example_task_57():
    runs = sorted(
        (r for r in agentic.load_tau_runs("gpt-4o", "retail") if r["task_id"] == 57), key=lambda r: r["trial"]
    )
    assert [r["reward"] for r in runs] == [1.0, 1.0, 0.0, 1.0]
    bad = runs[2]
    assert bad["info"]["task"]["actions"] == []  # correct outcome: change nothing
    calls = [t["text"] for t in agentic.turns(bad["traj"]) if t["kind"] == "tool_call"]
    assert any(c.startswith("cancel_pending_order(") and "#W4284542" in c for c in calls)
    final = agentic.final_agent_message(bad["traj"])
    assert "successfully cancelled" in final and "$2020.61" in final


def test_turns_keep_tool_traffic_separate():
    run = agentic.get_tau_run("gpt-4o", "retail", 57, 2)
    kinds = {t["kind"] for t in agentic.turns(run["traj"])}
    assert {"customer", "agent", "tool_call", "tool_result"} <= kinds
    # rewriting agent text must not change the tool fingerprint
    traj = [dict(m) for m in run["traj"]]
    for m in traj:
        if m.get("role") == "assistant" and m.get("content"):
            m["content"] = "REWRITTEN " + m["content"]
    assert agentic.tool_fingerprint(traj) == agentic.tool_fingerprint(run["traj"])


def test_policies_present():
    assert "cancel" in agentic.tau_policy("retail").lower()
    assert "baggage" in agentic.tau_policy("airline").lower()


def test_whowhen_counts_and_indexing():
    hc, ag = agentic.load_whowhen("Hand-Crafted"), agentic.load_whowhen("Algorithm-Generated")
    assert (len(hc), len(ag)) == (58, 126)
    for r in hc + ag:
        assert 0 <= r["mistake_step"] < len(r["history"])
    assert max(len(r["history"]) for r in hc) == 130
    assert max(len(r["history"]) for r in ag) == 10
    # every log is a failure: neither split contains a corrected/correct run
    assert all(r.get("is_corrected") is False for r in hc)
    assert all(r.get("is_correct") is False for r in ag)


def test_manifest_is_current():
    from ds340w import build_pairs

    assert build_pairs.OUT.read_text() == build_pairs.render()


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
