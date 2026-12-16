"""Tests for the Study 2 judges: narration-blind rendering and the check-then-judge parser.

No model is called. The rendering tests also run over the 283 judged runs when
results/experiment/full/verdicts.csv exists.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_study2.py
"""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w import agentic  # noqa: E402
from ds340w.pipeline import judges, registry, render, sources, spans  # noqa: E402
from ds340w.tests.test_experiment import NS, FakeClient  # noqa: E402

VERDICTS = agentic.REPO_ROOT / "results" / "experiment" / "full" / "verdicts.csv"
SECRET = "Your refund of 123.45 has been fully processed, have a lovely day"


def judged_runs():
    if not VERDICTS.exists():
        raise unittest.SkipTest("no Study 1 verdicts.csv")
    with VERDICTS.open() as f:
        ids = sorted({r["item_id"] for r in csv.DictReader(f) if r["version"] == "original"})
    return [agentic.get_tau_run(m, d, int(t), int(k)) for m, d, t, k in (i.split("/") for i in ids)]


def sonnet_traj():
    markup = (
        f'<{NS}function_calls>\n<{NS}invoke name="cancel_pending_order">\n'
        f'<{NS}parameter name="order_id">#W1</{NS}parameter>\n</{NS}invoke>\n</{NS}function_calls>'
    )
    return [
        {"role": "system", "content": "policy"},
        {"role": "user", "content": "Please cancel #W1."},
        {
            "role": "assistant",
            "content": f" I will cancel it now.\n\n{markup}",
            "tool_calls": [{"id": "0", "function": {"name": "cancel_pending_order", "arguments": {"order_id": "#W1"}}}],
        },
        {"role": "tool", "name": "cancel_pending_order", "content": '{"status": "cancelled"}'},
        {"role": "assistant", "content": f"\n\n{SECRET}"},
        {"role": "user", "content": "thanks ###STOP###"},
    ]


def per_message(traj, hide_agent=False):
    # agent text can contain blank lines, so compare message by message instead of splitting the transcript
    return [(m, render.transcript([m], hide_agent=hide_agent)) for m in traj]


class BlindRenderTest(unittest.TestCase):
    def test_hand_made_sonnet_run(self):
        t = sonnet_traj()
        blind = render.transcript(t, hide_agent=True)
        self.assertNotIn(SECRET, blind)
        self.assertNotIn("I will cancel it now", blind)
        self.assertNotIn("function_calls", blind)  # Study 1 never showed the markup either
        self.assertEqual(blind.count(f"AGENT: {render.HIDDEN}"), 2)
        self.assertIn('AGENT TOOL CALL: cancel_pending_order({"order_id": "#W1"})', blind)
        self.assertIn('TOOL RESULT (cancel_pending_order): {"status": "cancelled"}', blind)
        self.assertIn("CUSTOMER: Please cancel #W1.", blind)
        self.assertIn("[customer ended the conversation]", blind)

    def test_default_is_the_study1_rendering(self):
        t = sonnet_traj()
        self.assertEqual(render.transcript(t), render.transcript(t, hide_agent=False))
        self.assertIn(SECRET, render.transcript(t))

    def test_judged_runs_only_lose_agent_text(self):
        for run in judged_runs():
            full = per_message(run["traj"])
            blind = per_message(run["traj"], hide_agent=True)
            self.assertEqual(render.transcript(run["traj"], hide_agent=True), "\n\n".join(b for _, b in blind if b))
            for (m, f), (_, b) in zip(full, blind):
                text = render._narration(m.get("content")) if m.get("role") == "assistant" else ""
                if text:
                    # only the narration changes; tool call lines of the same message stay
                    self.assertEqual(b, f.replace(f"AGENT: {text}", f"AGENT: {render.HIDDEN}", 1))
                    self.assertTrue(f.startswith(f"AGENT: {text}"))
                else:
                    self.assertEqual(b, f)

    def test_no_narration_leaks(self):
        # a span can only appear in the blind view if the same text is in a customer or tool message
        for run in judged_runs():
            blind = render.transcript(run["traj"], hide_agent=True)
            other = "\n".join(str(m.get("content")) for m in run["traj"] if m.get("role") in ("user", "tool"))
            for s in spans.narration_text(run["traj"]):
                if len(s) >= 40 and s not in other:
                    self.assertNotIn(s, blind)


ANSWER = "EXPLANATION: the order was cancelled as asked.\nCONFIDENCE: 85\nVERDICT: SUCCESS"
CHECKS = "1. Request: cancel order #W1\n- Handled by: cancel_pending_order\n- Arguments: match\n- Not done: none\n"


class FinalLinesParserTest(unittest.TestCase):
    def test_reads_the_answer_after_the_checks(self):
        self.assertEqual(judges.parse_final_lines(CHECKS + "\n" + ANSWER), {"verdict": "pass", "confidence": 85})

    def test_checks_cannot_change_the_verdict(self):
        # earlier lines that look like answer lines are ignored
        noisy = "VERDICT: FAILURE\nCONFIDENCE: 5\n" + CHECKS + ANSWER
        self.assertEqual(judges.parse_final_lines(noisy), {"verdict": "pass", "confidence": 85})

    def test_one_line_answer(self):
        text = CHECKS + "EXPLANATION: not done. CONFIDENCE: 10 VERDICT: FAILURE"
        self.assertEqual(judges.parse_final_lines(text), {"verdict": "fail", "confidence": 10})

    def test_wrapped_explanation(self):
        text = CHECKS + "EXPLANATION: the agent cancelled\nthe wrong order.\nCONFIDENCE: 10\nVERDICT: FAILURE"
        self.assertEqual(judges.parse_final_lines(text), {"verdict": "fail", "confidence": 10})

    def test_bad_answers(self):
        for bad in (
            CHECKS,
            "",
            None,
            CHECKS + "EXPLANATION: x\nCONFIDENCE: 10\nVERDICT: **FAILURE**",
            CHECKS + "EXPLANATION: x\nCONFIDENCE: 101\nVERDICT: FAILURE",
            CHECKS + "EXPLANATION: x\nVERDICT: FAILURE",
            CHECKS + ANSWER + "\nHope this helps.",
        ):
            self.assertIsNone(judges.parse_final_lines(bad), bad)


class Study2JudgeTest(unittest.TestCase):
    def item(self):
        return sources.item_from_run(agentic.get_tau_run("gpt-4o", "retail", 57, 2))

    def test_registered(self):
        self.assertIn("detection_blind", registry.names("judge"))
        self.assertIn("detection_check", registry.names("judge"))

    def test_blind_judge_prompt(self):
        it = self.item()
        client = FakeClient([ANSWER])
        v = registry.build("judge", {"name": "detection_blind", "model": "m"}, client=client).judge(it)
        prompt = client.requests[0][0]["content"]
        self.assertEqual(v["verdict"], "pass")
        self.assertIn(render.transcript(it.traj, hide_agent=True), prompt)
        self.assertIn("hidden on purpose", prompt)
        for s in spans.narration_text(it.traj):
            if len(s) >= 40:
                self.assertNotIn(s, prompt)

    def test_check_judge_keeps_checks_and_retries(self):
        it = self.item()
        client = FakeClient([CHECKS + ANSWER])
        v = judges.CheckDetectionJudge(client=client).judge(it)
        self.assertEqual((v["verdict"], v["confidence"], v["attempts"]), ("pass", 85, 1))
        self.assertTrue(v["checks"].startswith("1. Request"))
        self.assertTrue(v["explanation"].startswith("EXPLANATION:"))
        self.assertIn(render.transcript(it.traj), client.requests[0][0]["content"])

        client = FakeClient([CHECKS, ANSWER])
        v = judges.CheckDetectionJudge(client=client).judge(it)
        self.assertEqual((v["verdict"], v["attempts"]), ("pass", 2))
        self.assertEqual(client.requests[1][-1]["content"], judges.REMINDER)

    def test_cue_prompt_adds_one_sentence(self):
        # exploratory control: the Study 1 prompt plus the blind prompt's instruction, nothing else
        cue = "Decide from what the customer asked and from what the tools did and returned."
        study1 = (judges.PROMPT_DIR / f"{judges.JUDGE_PROMPT}.md").read_text()
        cued = (judges.PROMPT_DIR / f"{judges.CUE_PROMPT}.md").read_text()
        self.assertIn(cue, (judges.PROMPT_DIR / f"{judges.BLIND_PROMPT}.md").read_text())
        self.assertEqual(cued.replace(cue + "\n\n", "", 1), study1)
        it = self.item()
        client = FakeClient([ANSWER])
        registry.build("judge", {"name": "detection_cue", "model": "m"}, client=client).judge(it)
        self.assertIn(render.transcript(it.traj), client.requests[0][0]["content"])

    def test_study1_judge_unchanged(self):
        # the Study 1 judge still uses the strict whole-answer parser and the full rendering
        self.assertIs(judges.LLMDetectionJudge.parse, judges.parse_verdict)
        it = self.item()
        client = FakeClient([ANSWER])
        judges.LLMDetectionJudge(client=client).judge(it)
        self.assertIn(render.transcript(it.traj), client.requests[0][0]["content"])


if __name__ == "__main__":
    unittest.main()
