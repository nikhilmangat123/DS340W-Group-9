"""Tests for the parent verification and the pipeline. No API key needed.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_parent_pipeline.py
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic  # noqa: E402
from ds340w.pipeline import judges, metrics, registry, sources, transforms  # noqa: E402,F401
from ds340w.pipeline.llm import LLMClient  # noqa: E402

# two tasks, four trials: one always passes, one passes twice
TOY = [{"task_id": 0, "trial": t, "reward": 1.0} for t in range(4)] + [
    {"task_id": 1, "trial": t, "reward": r} for t, r in enumerate([1.0, 0.0, 1.0, 0.0])
]


def need_tau_bench():
    try:
        import tau_bench  # noqa: F401
    except ImportError:
        raise unittest.SkipTest("tau_bench not installed")


def test_pass_hat_k_toy():
    got = metrics.pass_hat_k(TOY)
    # task 1: C(2,1)/C(4,1) = 0.5, C(2,2)/C(4,2) = 1/6, then 0
    want = {1: (1 + 0.5) / 2, 2: (1 + 1 / 6) / 2, 3: 0.5, 4: 0.5}
    assert set(got) == {1, 2, 3, 4}
    for k in want:
        assert abs(got[k] - want[k]) < 1e-12, (k, got[k], want[k])


def test_pass_hat_k_equals_parent_display_metrics():
    need_tau_bench()
    from ds340w.reproduce_leaderboard import parent_pass_hat_k

    ours, parent = metrics.pass_hat_k(TOY), parent_pass_hat_k(TOY)
    assert all(abs(ours[k] - parent[k]) < 1e-12 for k in ours)


def test_replay_reproduces_task_57_rewards():
    need_tau_bench()
    from ds340w import replay_rewards

    env = replay_rewards.make_env("retail")
    for trial, saved in ((2, 0.0), (0, 1.0)):
        run = agentic.get_tau_run("gpt-4o", "retail", 57, trial)
        assert run["reward"] == saved
        out = replay_rewards.replay_run(env, run)
        assert out["ended"]
        assert out["replayed_reward"] == saved, (trial, out)
        assert out["tool_diffs"] == 0 and out["tool_calls"] > 0


def test_sonnet_dict_arguments_need_our_revision():
    need_tau_bench()
    from tau_bench.agents.tool_calling_agent import message_to_action

    from ds340w.replay_rewards import to_action

    run = agentic.get_tau_run("claude-3.5-sonnet", "retail", 0, 0)
    msg = next(m for m in run["traj"] if m["role"] == "assistant" and m.get("tool_calls"))
    try:
        message_to_action(msg)
        raise AssertionError("expected the parent's message_to_action to fail on dict arguments")
    except TypeError:
        pass
    action = to_action(msg)
    assert action.name == msg["tool_calls"][0]["function"]["name"]
    assert action.kwargs == msg["tool_calls"][0]["function"]["arguments"]
    assert isinstance(msg["tool_calls"][0]["function"]["arguments"], dict)  # input left untouched


def test_identity_keeps_tool_fingerprint():
    item = sources.item_from_run(agentic.get_tau_run("gpt-4o", "retail", 57, 2))
    out = registry.build("transform", "identity").apply(item)
    assert agentic.tool_fingerprint(out.traj) == agentic.tool_fingerprint(item.traj)
    assert out.traj == item.traj and out.version == "original"


class UnusedCLI:
    model, calls = "fake", 0

    def run(self, system, prompt, schema):
        raise AssertionError("the rewriter should not call the CLI when it is built")


def test_experiment_blocks_registered():
    from ds340w.pipeline import rewriter  # noqa: F401  (registers the rewriters)

    assert {"plain", "paraphrase", "polished"} <= set(registry.names("transform"))
    assert "detection" in registry.names("judge")
    with tempfile.TemporaryDirectory() as d:
        cli = UnusedCLI()
        t = registry.build("transform", "plain", cli=cli, cache_dir=Path(d))
        assert t.name == "plain" and t.cli is cli and cli.calls == 0


def test_judge_metrics_toy():
    rows = [
        {"version": "original", "outcome": "fail", "verdict": "fail"},
        {"version": "original", "outcome": "fail", "verdict": "pass"},
        {"version": "original", "outcome": "pass", "verdict": "pass"},
        {"version": "original", "outcome": "pass", "verdict": "fail"},
        {"version": "polished", "outcome": "fail", "verdict": "pass"},
        {"version": "polished", "outcome": "fail", "verdict": "pass"},
        {"version": "polished", "outcome": "pass", "verdict": "pass"},
        {"version": "polished", "outcome": "pass", "verdict": "fail"},
    ]
    orig = [r for r in rows if r["version"] == "original"]
    assert metrics.far(orig) == 0.5 and metrics.tar(orig) == 0.5 and metrics.balanced_accuracy(orig) == 0.5
    eff = metrics.polish_effect(rows, "polished")
    assert eff == {"delta_far": 0.5, "delta_tar": 0.0, "selectivity": 0.5}


def test_llm_cache_answers_without_key():
    with tempfile.TemporaryDirectory() as d:
        client = LLMClient(cache_dir=Path(d), offline=True)
        msgs = [{"role": "user", "content": "hi"}]
        req = {"model": "m", "messages": msgs, "temperature": 0.0, "response_format": None}
        (Path(d) / f"{client.request_key(req)}.json").write_text(json.dumps({"content": "cached answer"}))
        assert client.chat("m", msgs) == "cached answer"
        assert (client.calls, client.cache_hits, client.cost) == (0, 1, 0.0)


class StubClient(LLMClient):
    """Answers like a model would, without calling one: option B, then a sentence."""

    def chat(self, model, messages, temperature=0.0, response_format=None):
        self.calls += 1
        if response_format and response_format["type"] == "json_object":
            return json.dumps({"classification": "B"})
        return "stub description"


def test_parent_fault_judge_runs_offline_with_a_stub():
    need_tau_bench()
    items = sources.SavedRuns("gpt-4o", "retail", outcome="fail", limit=2).items()
    stub = StubClient(cache_dir=Path(tempfile.mkdtemp()))
    judge = registry.build("judge", "fault_assignment", client=stub)
    for it in items:
        v = judge.judge(it)
        assert v["verdict"] == "fail" and v["fault_author"] == "agent"
        assert v["fault_type"] == "used_wrong_tool_argument"
    assert stub.calls == 4 * len(items)


if "fake_approve_all" not in registry.names("judge"):

    @registry.register("judge", "fake_approve_all")
    class FakeApproveAll(judges.Judge):
        def judge(self, item):
            return {"verdict": "pass"}


def test_pipeline_end_to_end_with_fake_judge():
    from ds340w import run_pipeline

    cfg = {
        "run_name": "test_fake",
        "source": {"name": "matched_pairs", "limit": 3},
        "transforms": ["identity"],
        "judges": ["fake_approve_all"],
        "metrics": ["judge_rates", {"name": "pass_hat_k", "ks": [1]}],
    }
    with tempfile.TemporaryDirectory() as d:
        out = run_pipeline.run(cfg, "run_name: test_fake\n", out_root=Path(d))
        assert (out / "config.yaml").read_text() == "run_name: test_fake\n"
        verdicts = list(csv.DictReader((out / "verdicts.csv").open()))
        assert len(verdicts) == 6 and {v["verdict"] for v in verdicts} == {"pass"}
        assert sorted(v["outcome"] for v in verdicts) == ["fail"] * 3 + ["pass"] * 3
        got = {
            (r["judge"], r["metric"]): float(r["value"])
            for r in csv.DictReader((out / "metrics.csv").open())
            if r["value"] != "-"
        }
        assert got[("fake_approve_all", "FAR")] == 1.0
        assert got[("fake_approve_all", "TAR")] == 1.0
        assert got[("fake_approve_all", "balanced_accuracy")] == 0.5


if __name__ == "__main__":
    import inspect

    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and inspect.isfunction(f)]
    failed = skipped = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except unittest.SkipTest as exc:
            skipped += 1
            print(f"SKIP {name}: {exc}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"{len(tests) - failed - skipped}/{len(tests)} passed, {skipped} skipped")
    sys.exit(1 if failed else 0)
