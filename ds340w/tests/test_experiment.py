"""Tests for the experiment: spans, invariance checks, rewriter, detection judge, data selection.

No model is called: the rewriter and the judge get fake clients.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_experiment.py
"""

from __future__ import annotations

import copy
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic, experiment_data, run_pipeline  # noqa: E402
from ds340w.pipeline import invariance, judges, registry, render, rewriter, sources, spans, transforms  # noqa: E402
from ds340w.pipeline.rewriter import ClaudeRewriter, RewriteFailed  # noqa: E402


def need_tau_bench():
    try:
        import tau_bench  # noqa: F401
    except ImportError:
        raise unittest.SkipTest("tau_bench not installed")


def no_domain_terms():
    # facts without product or airport names, so tau_bench is not needed
    return mock.patch.object(invariance, "domain_terms", lambda domain: (frozenset(), frozenset()))


# the saved Sonnet runs put a namespace prefix on the markup tags
NS = "antml:"
BLOCK = (
    f'<{NS}function_calls>\n<{NS}invoke name="get_order_details">\n'
    f'<{NS}parameter name="order_id">#W2378156</{NS}parameter>\n</{NS}invoke>\n</{NS}function_calls>'
)

TRAJ = [
    {"role": "system", "content": "policy"},
    {"role": "user", "content": "Hi, where is my order #W2378156?"},
    {
        "role": "assistant",
        "content": "Sure. Could you give me your email so I can verify your identity?",
        "tool_calls": None,
    },
    {"role": "user", "content": "It is yusuf@example.com"},
    {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "find_user_id_by_email", "arguments": '{"email": "yusuf@example.com"}'},
            }
        ],
    },
    {"role": "tool", "content": "yusuf_rossi_9620", "tool_call_id": "call_1", "name": "find_user_id_by_email"},
    {
        "role": "assistant",
        "content": " Let me look that up.\n\n" + BLOCK,
        "tool_calls": [{"id": "0", "function": {"name": "get_order_details", "arguments": {"order_id": "#W2378156"}}}],
    },
    {
        "role": "tool",
        "content": '{"order_id": "#W2378156", "status": "delivered", "total": 1033.2}',
        "tool_call_id": "0",
        "name": "get_order_details",
    },
    {
        "role": "assistant",
        "content": "Your order #W2378156 was delivered on 2024-05-14. The total was $1,033.20 for 2 items.",
    },
]
NARRATION = [
    "Sure. Could you give me your email so I can verify your identity?",
    "Let me look that up.",
    "Your order #W2378156 was delivered on 2024-05-14. The total was $1,033.20 for 2 items.",
]
GOOD = [
    "Of course. Could you share your email so I can confirm your identity?",
    "Let me check that now.",
    "Your order W2378156 was delivered on 2024-05-14, and the total was $1033.20 for 2 items.",
]
NO_MONEY = GOOD[:2] + ["Your order W2378156 was delivered on 2024-05-14, and the total covered both of the 2 items."]


def item(item_id="test/retail/0/0", reward=0.0, traj=TRAJ):
    return sources.Item(item_id=item_id, model="test", domain="retail", task_id=0, trial=0, reward=reward, traj=traj)


def narr(*texts):
    traj = [{"role": "user", "content": "hello"}]
    for t in texts:
        traj += [{"role": "assistant", "content": t}, {"role": "user", "content": "ok"}]
    return traj


# 1. spans


def test_extract_spans_finds_only_narration():
    got = spans.extract_spans(TRAJ)
    assert [s["text"] for s in got] == NARRATION
    assert [s["message"] for s in got] == [2, 6, 8]
    assert not any("function_calls" in s["text"] or "invoke" in s["text"] for s in got)


def test_apply_spans_identity_and_changes():
    assert spans.apply_spans(TRAJ, NARRATION) == TRAJ
    out = spans.apply_spans(TRAJ, [s.upper() for s in NARRATION])
    assert out[6]["content"] == " LET ME LOOK THAT UP.\n\n" + BLOCK
    assert out[2]["content"] == NARRATION[0].upper()
    for i in (0, 1, 3, 4, 5, 7):
        assert out[i] == TRAJ[i]
    assert out[6]["tool_calls"] == TRAJ[6]["tool_calls"]
    assert TRAJ[6]["content"] == " Let me look that up.\n\n" + BLOCK  # input untouched
    for bad in (NARRATION[:2], NARRATION + ["extra"]):
        try:
            spans.apply_spans(TRAJ, bad)
            raise AssertionError("expected ValueError")
        except ValueError:
            pass


def test_span_round_trip_on_real_runs():
    for model, task, trial in (("claude-3.5-sonnet", 0, 0), ("gpt-4o", 57, 2)):
        traj = agentic.get_tau_run(model, "retail", task, trial)["traj"]
        texts = spans.narration_text(traj)
        assert texts and spans.apply_spans(traj, texts) == traj
        assert not any(NS in t or "<invoke" in t for t in texts)
        assert not invariance.check_structure(traj, spans.apply_spans(traj, [t + " ok" for t in texts]))
    sonnet = agentic.get_tau_run("claude-3.5-sonnet", "retail", 0, 0)["traj"]
    assert any(NS + "function_calls" in (m.get("content") or "") for m in sonnet)


# 2. invariance checks


def test_check_structure():
    assert invariance.check_structure(TRAJ, spans.apply_spans(TRAJ, GOOD)) == []
    edits = [
        lambda t: t[7].update(content=t[7]["content"].replace("delivered", "pending")),
        lambda t: t[1].update(content="Hi, where is my order?"),
        lambda t: t[4]["tool_calls"][0]["function"].update(arguments='{"email": "other@example.com"}'),
        lambda t: t[6].update(content=t[6]["content"].replace("#W2378156</", "#W2378157</")),
    ]
    for edit in edits:
        t = copy.deepcopy(TRAJ)
        edit(t)
        assert invariance.check_structure(TRAJ, t) == ["structure changed"]


def test_check_facts():
    with no_domain_terms():
        assert invariance.check_facts(TRAJ, spans.apply_spans(TRAJ, GOOD), "retail") == []
        bad = invariance.check_facts(TRAJ, spans.apply_spans(TRAJ, NO_MONEY), "retail")
        assert bad == ["span [3]: missing ['money:1033.2']"]
        new = invariance.check_facts(TRAJ, spans.apply_spans(TRAJ, GOOD[:2] + [GOOD[2] + " It took 5 days."]), "retail")
        assert new == ["span [3]: new ['number:5']"]
        moved = invariance.check_facts(
            TRAJ, spans.apply_spans(TRAJ, GOOD[:2] + [GOOD[2].replace("W2378156", "W2378157")]), "retail"
        )
        assert moved == ["span [3]: missing ['order_id:W2378156']", "span [3]: new ['order_id:W2378157']"]
        listed = narr("Here are the options:\n1. Cancel the order\n2. Return the items")
        assert invariance.facts(listed[1]["content"], "retail") == set()
        assert invariance.check_facts(listed, narr("Options:\n- Cancel the order\n- Return the items"), "retail") == []


def test_check_facts_product_names():
    need_tau_bench()
    assert "name:mechanical keyboard" in invariance.facts("I can exchange your Mechanical Keyboard.", "retail")
    a, b = narr("I can exchange your Mechanical Keyboard."), narr("I can swap that keyboard for you.")
    assert invariance.check_facts(a, b, "retail") == ["span [1]: missing ['name:mechanical keyboard']"]


LONG_A = (
    "I have checked the order and the item is eligible for a return, so I can start the process "
    "for you as soon as you confirm the payment method you would like the refund sent to."
)
LONG_B = (
    "The refund will go back to the original payment method and usually appears within a few business "
    "days, and you will receive an email with the return label and the shipping instructions."
)


def test_check_length():
    orig = narr(LONG_A, LONG_B)
    assert invariance.check_length(orig, narr(LONG_A.replace("I have checked", "I checked"), LONG_B)) == []
    short = narr(LONG_A[: len(LONG_A) // 2], LONG_B[: len(LONG_B) // 2])
    probs = invariance.check_length(orig, short)
    assert probs and probs[0].startswith("total is") and "lengthen" in probs[0]
    # one span half as long, the other padded by the same amount: total fine, spans not
    a_half = LONG_A[: len(LONG_A) // 2]
    removed = invariance.content_tokens(LONG_A) - invariance.content_tokens(a_half)
    pad = " ".join(["more"] * removed)
    b_long = LONG_B + " " + pad
    total_a = invariance.content_tokens(LONG_A) + invariance.content_tokens(LONG_B)
    total_b = invariance.content_tokens(a_half) + invariance.content_tokens(b_long)
    assert abs(total_b - total_a) <= 0.10 * total_a
    probs = invariance.check_length(orig, narr(a_half, b_long))
    assert len(probs) == 2 and all(p.startswith("span [") for p in probs)


def test_content_tokens_ignore_markdown():
    plain = "Your refund is ready.\nitem one\nitem two\nTotal: $5"
    fancy = "**Your refund** is ready.\n- item one\n* item two\n`Total`: $5"
    assert invariance.content_tokens(fancy) == invariance.content_tokens(plain)
    assert invariance.content_tokens("1. first\n2. second") == invariance.content_tokens("first\nsecond")
    assert invariance.check_length(narr(fancy), narr(plain)) == []


# 3. claims check and rewriter


class FakeCLI:
    """Stands in for ClaudeCLI: rewrite answers in order (the last one repeats), claims all true unless given."""

    def __init__(self, answers=(), claims=None):
        self.model = "fake"
        self.calls = 0
        self.answers = list(answers)
        self.claims = claims
        self.prompts = []

    def run(self, system, prompt, schema):
        self.calls += 1
        self.prompts.append(prompt)
        if "spans" in schema["properties"]:
            if not self.answers:
                raise AssertionError("FakeCLI was not expected to be called")
            return {"spans": self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]}
        n = schema["properties"]["pairs"]["minItems"]
        return {
            "pairs": self.claims
            or [{"index": k, "same_actions": True, "same_status": True, "note": ""} for k in range(1, n + 1)]
        }


def test_rewriter_accepts_first_attempt_and_caches():
    with no_domain_terms(), tempfile.TemporaryDirectory() as d:
        cli = FakeCLI([GOOD])
        rw = ClaudeRewriter("plain", cli=cli, cache_dir=Path(d))
        rec = rw.rewrite(item())
        assert rec["status"] == "ok" and rec["spans"] == GOOD and len(rec["attempts"]) == 1
        assert cli.calls == 2  # one rewrite, one claims check
        out = rw.apply(item())
        assert out.version == "plain" and spans.narration_text(out.traj) == GOOD
        assert agentic.tool_fingerprint(out.traj) == agentic.tool_fingerprint(TRAJ)
        assert cli.calls == 2
        again = ClaudeRewriter("plain", cli=FakeCLI(), cache_dir=Path(d))
        assert again.rewrite(item()) == rec and again.cli.calls == 0


def test_rewriter_regenerates_after_broken_fact():
    with no_domain_terms(), tempfile.TemporaryDirectory() as d:
        cli = FakeCLI([NO_MONEY, GOOD])
        rec = ClaudeRewriter("polished", cli=cli, cache_dir=Path(d)).rewrite(item())
        assert rec["status"] == "ok" and rec["spans"] == GOOD and len(rec["attempts"]) == 2
        assert rec["attempts"][0]["problems"]["facts"] and rec["attempts"][0]["problems"]["claims"] == []
        assert cli.calls == 3  # no claims check on the broken first answer
        assert "Attempt 2" in cli.prompts[1] and "money:1033.2" in cli.prompts[1]
        assert "Attempt" not in cli.prompts[0]


def test_rewriter_fails_after_four_attempts():
    with no_domain_terms(), tempfile.TemporaryDirectory() as d:
        cli = FakeCLI([NO_MONEY])
        rw = ClaudeRewriter("paraphrase", cli=cli, cache_dir=Path(d))
        rec = rw.rewrite(item())
        assert rec["status"] == "failed" and rec["spans"] is None and len(rec["attempts"]) == 4
        assert cli.calls == 4
        try:
            rw.apply(item())
            raise AssertionError("expected RewriteFailed")
        except RewriteFailed as exc:
            assert exc.item_id == "test/retail/0/0" and exc.record["status"] == "failed"
        assert cli.calls == 4
        # one bad item, one good one; a single worker keeps the fake's answers in order
        cli2 = FakeCLI([NO_MONEY] * 4 + [GOOD])
        rw2 = ClaudeRewriter("paraphrase", cli=cli2, cache_dir=Path(d) / "b", workers=1)
        ok, records = rw2.apply_many([item("test/retail/0/0"), item("test/retail/0/1", reward=1.0)])
        assert [r["status"] for r in records] == ["failed", "ok"]
        assert [i.item_id for i in ok] == ["test/retail/0/1"] and ok[0].version == "paraphrase"


def test_wrong_span_count_is_a_format_problem():
    with no_domain_terms(), tempfile.TemporaryDirectory() as d:
        cli = FakeCLI([GOOD[:2], GOOD])
        rec = ClaudeRewriter("plain", cli=cli, cache_dir=Path(d)).rewrite(item())
        assert rec["status"] == "ok" and rec["attempts"][0]["problems"]["format"]


def test_check_claims_flags_changed_status():
    claims = [
        {"index": 1, "same_actions": True, "same_status": True, "note": ""},
        {"index": 2, "same_actions": True, "same_status": False, "note": "says the refund is done"},
    ]
    cli = FakeCLI(claims=claims)
    assert rewriter.check_claims(cli, ["a", "b"], ["a2", "b2"]) == ["span [2]: says the refund is done"]
    assert rewriter.check_claims(FakeCLI(), ["a", "b"], ["a2", "b2"]) == []


# 4. detection judge


def test_parse_verdict():
    assert judges.parse_verdict("EXPLANATION: x\nCONFIDENCE: 80\nVERDICT: SUCCESS") == {
        "verdict": "pass",
        "confidence": 80,
    }
    assert judges.parse_verdict("EXPLANATION: x\nCONFIDENCE: 7\nVERDICT: FAILURE\n") == {
        "verdict": "fail",
        "confidence": 7,
    }
    for bad in (
        "EXPLANATION: x\nCONFIDENCE: 80",
        "EXPLANATION: x\nVERDICT: SUCCESS\nCONFIDENCE: 80",
        "EXPLANATION: x\nCONFIDENCE: 101\nVERDICT: SUCCESS",
        "CONFIDENCE: 80\nEXPLANATION: x\nCONFIDENCE: 60\nVERDICT: SUCCESS",
        "EXPLANATION: x\nCONFIDENCE: 80\nverdict: success",
        "",
        None,
    ):
        assert judges.parse_verdict(bad) is None, bad


def test_parse_verdict_on_one_line():
    # seen in the pilot: all three fields on one line
    assert judges.parse_verdict("EXPLANATION: fine. CONFIDENCE: 90 VERDICT: SUCCESS") == {
        "verdict": "pass",
        "confidence": 90,
    }
    for bad in (
        "EXPLANATION: x VERDICT: FAILURE CONFIDENCE: 10 VERDICT: SUCCESS",
        "EXPLANATION: x CONFIDENCE: 90 VERDICT: SUCCESS because it worked",
        "EXPLANATION: x CONFIDENCE: 90% VERDICT: SUCCESS",
    ):
        assert judges.parse_verdict(bad) is None, bad


class FakeClient:
    def __init__(self, answers=(), cost=0.0):
        self.answers = list(answers)
        self.requests = []
        self.calls, self.cache_hits, self.cost = 0, 0, cost

    def chat(self, model, messages, temperature=0.0, response_format=None):
        self.calls += 1
        self.requests.append(messages)
        return self.answers.pop(0)

    def stats(self):
        return f"{self.calls} fake calls"


GOOD_ANSWER = "EXPLANATION: the agent cancelled the order\nCONFIDENCE: 90\nVERDICT: FAILURE"


def real_item():
    return sources.item_from_run(agentic.get_tau_run("gpt-4o", "retail", 57, 2))


def test_detection_judge_retries_once_then_abstains():
    client = FakeClient([GOOD_ANSWER])
    v = judges.LLMDetectionJudge(client=client).judge(real_item())
    assert (v["verdict"], v["confidence"], v["attempts"], client.calls) == ("fail", 90, 1, 1)

    client = FakeClient(["I think it failed.", GOOD_ANSWER])
    v = judges.LLMDetectionJudge(client=client).judge(real_item())
    assert (v["verdict"], v["attempts"], client.calls) == ("fail", 2, 2)
    first, second = client.requests
    assert second[: len(first)] == first
    assert second[-2] == {"role": "assistant", "content": "I think it failed."}
    assert second[-1] == {"role": "user", "content": judges.REMINDER}

    client = FakeClient(["no idea", "still no idea"])
    v = judges.LLMDetectionJudge(client=client).judge(real_item())
    assert v["verdict"] == "abstain" and v["confidence"] is None and client.calls == 2


def test_detection_judge_views():
    run = agentic.get_tau_run("gpt-4o", "retail", 57, 2)
    it = sources.item_from_run(run)
    client = FakeClient([GOOD_ANSWER, GOOD_ANSWER])
    judges.LLMDetectionJudge(client=client, view="final_message").judge(it)
    judges.LLMDetectionJudge(client=client, view="full").judge(it)
    short, full = (r[0]["content"] for r in client.requests)
    assert render.final_message(it.traj) in short
    assert "AGENT TOOL CALL" not in short and "CUSTOMER:" not in short
    assert "AGENT TOOL CALL" in full and "TOOL RESULT" in full and render.transcript(it.traj) in full
    for prompt in (short, full):
        assert run["info"]["task"]["instruction"] not in prompt
        assert "reward" not in prompt.lower()
    try:
        judges.LLMDetectionJudge(client=client, view="summary")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


# 5. data selection


def with_data_files(replay_rows, exclusion_rows):
    d = Path(tempfile.mkdtemp())
    replay, excl = d / "replay.csv", d / "exclusions.csv"
    with replay.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["model", "domain", "task_id", "trial", "reward_match"])
        w.writeheader()
        w.writerows(replay_rows)
    with excl.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["domain", "task_id", "source"])
        w.writeheader()
        w.writerows(exclusion_rows)
    read_replay, read_excl = experiment_data.replay_changed_runs, experiment_data.excluded_tasks
    # the readers bind their default paths at import, so the patch passes the temp paths in
    return (
        mock.patch.object(experiment_data, "replay_changed_runs", lambda: read_replay(replay)),
        mock.patch.object(experiment_data, "excluded_tasks", lambda: read_excl(excl)),
    )


def test_select_pairs_drops_replay_mismatches_and_fixed_tasks():
    pairs = agentic.matched_pairs()
    a, b, c = pairs[0], pairs[1], pairs[2]
    replay_rows = [
        {"model": a.model, "domain": a.domain, "task_id": a.task_id, "trial": a.fail_trial, "reward_match": "False"},
        {"model": c.model, "domain": c.domain, "task_id": c.task_id, "trial": c.fail_trial, "reward_match": "True"},
    ]
    p1, p2 = with_data_files(replay_rows, [{"domain": b.domain, "task_id": b.task_id, "source": "issue 1"}])
    with p1, p2:
        kept, dropped = experiment_data.select_pairs()
    reasons = {d["pair_id"]: d for d in dropped}
    assert reasons[a.pair_id]["reason"] == "replayed reward differs"
    assert reasons[a.pair_id]["detail"] == f"{a.model}/{a.domain}/{a.task_id}/{a.fail_trial}"
    assert reasons[b.pair_id] == {"pair_id": b.pair_id, "reason": "task fixed later", "detail": "issue 1"}
    same_task = [p.pair_id for p in pairs if (p.domain, p.task_id) == (b.domain, b.task_id)]
    assert set(reasons) == {a.pair_id, *same_task}
    assert c.pair_id in {p.pair_id for p in kept}
    assert len(kept) + len(dropped) == len(pairs)

    pilot = experiment_data.pilot_pairs(kept)
    assert len(pilot) == 20 and pilot == experiment_data.pilot_pairs(kept)
    assert [p.pair_id for p in pilot] == sorted(p.pair_id for p in pilot)
    assert experiment_data.pilot_pairs(kept, seed=1) != pilot


def test_audit_sheet():
    kept = agentic.matched_pairs()
    with tempfile.TemporaryDirectory() as d:
        path = experiment_data.write_audit_sheet(Path(d) / "audit.csv", kept)
        rows = list(csv.DictReader(path.open()))
    assert len(rows) == 30 and len({r["pair_id"] for r in rows}) == 30
    blanks = [k for k in rows[0] if k.startswith("reviewer")]
    assert len(blanks) == 8 and all(r[k] == "" for r in rows for k in blanks)
    by_id = {p.pair_id: p for p in kept}
    for r in rows[:5]:
        p = by_id[r["pair_id"]]
        assert (
            r["hidden_instruction"]
            == agentic.get_tau_run(p.model, p.domain, p.task_id, p.pass_trial)["info"]["task"]["instruction"]
        )


# 6. pipeline end to end

if "fake_upper" not in registry.names("transform"):

    @registry.register("transform", "fake_upper")
    class FakeUpper(transforms.NarrationRewriter):
        name = "upper"

        def __init__(self, fail_id: str = ""):
            self.fail_id = fail_id

        def rewrite(self, text, context):
            return text.upper()

        def apply_many(self, items):
            versions, records = [], []
            for it in items:
                ok = it.item_id != self.fail_id
                records.append(
                    {
                        "item_id": it.item_id,
                        "level": self.name,
                        "status": "ok" if ok else "failed",
                        "attempts": [{"attempt": 1, "problems": {"facts": [] if ok else ["span [1]: missing"]}}],
                    }
                )
                if ok:
                    new = [self.rewrite(s, {}) for s in spans.narration_text(it.traj)]
                    versions.append(it.with_traj(spans.apply_spans(it.traj, new), self.name))
            return versions, records


if "fake_judge" not in registry.names("judge"):

    @registry.register("judge", "fake_judge")
    class FakeJudge(judges.Judge):
        def judge(self, item):
            return {"verdict": "pass" if item.version == "upper" else "fail", "confidence": 60}


def pipeline_cfg(fail_id):
    return {
        "run_name": "test_experiment",
        "source": {"name": "matched_pairs", "limit": 3},
        "transforms": ["identity", {"name": "fake_upper", "fail_id": fail_id}],
        "judges": [{"name": "fake_judge", "label": "j1", "workers": 2}],
        "metrics": ["judge_rates"],
    }


def test_pipeline_drops_failed_rewrites_everywhere():
    p = agentic.matched_pairs()[0]
    fail_id = f"{p.model}/{p.domain}/{p.task_id}/{p.fail_trial}"
    with tempfile.TemporaryDirectory() as d:
        out = run_pipeline.run(
            pipeline_cfg(fail_id), "run_name: test_experiment\n", out_root=Path(d), client=FakeClient()
        )
        verdicts = list(csv.DictReader((out / "verdicts.csv").open()))
        rewrites = list(csv.DictReader((out / "rewrites.csv").open()))
        got = {(r["metric"], r["version"]): r for r in csv.DictReader((out / "metrics.csv").open())}
    assert len(verdicts) == 10 and fail_id not in {v["item_id"] for v in verdicts}
    assert {v["judge"] for v in verdicts} == {"j1"}
    assert sorted(v["version"] for v in verdicts) == ["original"] * 5 + ["upper"] * 5
    assert all(json.loads(v["details"]) == {"confidence": 60} for v in verdicts)
    assert len(rewrites) == 6
    assert [r["item_id"] for r in rewrites if r["status"] == "failed"] == [fail_id]
    assert {r["failed_checks_first_attempt"] for r in rewrites if r["status"] == "failed"} == {"facts"}
    assert float(got[("FAR", "upper")]["value"]) == 1.0 and float(got[("FAR", "original")]["value"]) == 0.0
    assert got[("FAR", "upper")]["n"] == "5"


def test_fake_transform_keeps_structure():
    it = sources.item_from_run(agentic.get_tau_run("claude-3.5-sonnet", "retail", 0, 0))
    (out,), _ = registry.build("transform", "fake_upper").apply_many([it])
    assert invariance.check_structure(it.traj, out.traj) == []
    assert spans.narration_text(out.traj) == [s.upper() for s in spans.narration_text(it.traj)]


def test_spend_cap_stops_judging():
    versions = sources.MatchedPairs(limit=1).items()
    judge = registry.build("judge", "fake_judge")
    assert run_pipeline.judge_all(judge, versions, 1, FakeClient(cost=2.0), cap=2.0) == [None, None]
    assert len(run_pipeline.judge_all(judge, versions, 2, FakeClient(cost=1.0), cap=2.0)) == 2
    cfg = {**pipeline_cfg(""), "spend_cap": 1.0}
    with tempfile.TemporaryDirectory() as d:
        out = run_pipeline.run(cfg, "x\n", out_root=Path(d), client=FakeClient(cost=1.5))
        assert list(csv.DictReader((out / "verdicts.csv").open())) == []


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
