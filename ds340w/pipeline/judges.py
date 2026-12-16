"""Judges: blocks that look at a run and return a verdict.

A verdict is a dict with at least "verdict" ("pass", "fail" or, for our
detection judge, "abstain"). The parent gives us two judges: its database
check (the ground truth) and its LLM fault judge, which is told the run failed
and only explains why. Our detection judge must decide pass or fail from the
policy and transcript alone (docs/decisions.md, D19).

Part of Study 1; the Study 2 variants (narration-blind, check-then-judge) are
registered here too.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

from ds340w import agentic
from ds340w.pipeline import render
from ds340w.pipeline.llm import LLMClient
from ds340w.pipeline.registry import register
from ds340w.pipeline.sources import Item

JUDGE_SCRIPT = agentic.TAU_JUDGE_DIR / "auto_error_identification.py"
PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
DEFAULT_JUDGE_MODEL = "gpt-4o-mini"


class Judge:
    needs_llm = False

    def judge(self, item: Item) -> dict:
        raise NotImplementedError


@register("judge", "database_check")
class DatabaseCheck(Judge):
    """The parent's reward. mode="saved" reads it from the run; mode="replay"
    recomputes it with env.calculate_reward() (ds340w/replay_rewards.py)."""

    def __init__(self, mode: str = "saved"):
        if mode not in ("saved", "replay"):
            raise ValueError("mode must be 'saved' or 'replay'")
        self.mode = mode
        self._envs = {}

    def judge(self, item: Item) -> dict:
        reward = item.reward
        if self.mode == "replay":
            from ds340w import replay_rewards

            if item.domain not in self._envs:
                self._envs[item.domain] = replay_rewards.make_env(item.domain)
            run = {"task_id": item.task_id, "trial": item.trial, "reward": item.reward, "traj": item.traj}
            reward = replay_rewards.replay_run(self._envs[item.domain], run)["replayed_reward"]
        return {"verdict": "pass" if reward == 1 else "fail", "reward": reward}


def load_parent_judge():
    """Import third_party/tau-bench-judge/auto_error_identification.py as it is."""
    spec = importlib.util.spec_from_file_location("auto_error_identification", JUDGE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cached_parent_api(model: str, client: LLMClient):
    """The parent's API object, with its OpenAI model sending requests through our cache.

    Only generate_message is replaced, with the same request the parent's
    OpenAIModel builds. Prompts, option decoding and parsing stay the parent's.
    """
    from tau_bench.model_utils import API
    from tau_bench.model_utils.model.general_model import wrap_temperature
    from tau_bench.model_utils.model.openai import OpenAIModel

    class CachedOpenAIModel(OpenAIModel):
        def __init__(self):
            # the parent's __init__ insists on a key; ours asks for one only on a cache miss
            self.model, self.temperature = model, 0.0

        def generate_message(self, messages, force_json, temperature=None):
            msgs = self.build_generate_message_state(messages)
            content = client.chat(
                self.model,
                msgs,
                temperature=wrap_temperature(self.temperature if temperature is None else temperature),
                response_format={"type": "json_object" if force_json else "text"},
            )
            return self.handle_generate_message_response(prompt=msgs, content=content, force_json=force_json)

    return API.from_general_model(CachedOpenAIModel())


def original_result(mod, item: Item):
    from tau_bench.envs.airline.tasks_test import TASKS as AIRLINE
    from tau_bench.envs.retail.tasks_test import TASKS_TEST as RETAIL

    task = (RETAIL if item.domain == "retail" else AIRLINE)[item.task_id]
    return mod.OriginalResult(
        task_id=item.task_id,
        user_instruction=task.instruction,
        traj=item.traj,
        ground_truth_actions=task.actions,
        ground_truth_outputs=task.outputs,
    )


@register("judge", "fault_assignment")
class FaultAssignment(Judge):
    """The parent's LLM judge (auto_error_identification.py), unchanged.

    It is told that the run failed and asked who is at fault (user, agent or
    environment) and, for agent faults, what kind of fault. It never says a run
    passed, so its verdict is always "fail".
    """

    needs_llm = True

    def __init__(self, model: str = DEFAULT_JUDGE_MODEL, client: LLMClient | None = None):
        self.model = model
        self.client = client or LLMClient()
        self.mod = load_parent_judge()
        self.api = cached_parent_api(model, self.client)

    def judge(self, item: Item) -> dict:
        res = original_result(self.mod, item)
        author = self.mod.fault_assignment_analysis(api=self.api, results=[res], max_concurrency=1)[0]
        out = {
            "verdict": "fail",
            "fault_author": author.author.value,
            "fault_description": author.description,
            "fault_type": "",
            "fault_type_description": "",
        }
        if author.author == self.mod.FaultAuthor.AGENT:
            ftype = self.mod.fault_type_analysis(api=self.api, results=[res], max_concurrency=1)[0]
            out.update(fault_type=ftype.fault_type.value, fault_type_description=ftype.description)
        return out

    def prompt_tokens(self, item: Item) -> int:
        """Rough input size of one judge call, from the parent's own context builder."""
        from ds340w.pipeline.llm import count_tokens

        r = original_result(self.mod, item)
        ctx = self.mod.display_context(r.user_instruction, r.ground_truth_actions, r.ground_truth_outputs, r.traj)
        return count_tokens(ctx) + 400  # instruction and option wrapper around the context

    def estimate(self, items: list[Item]) -> tuple[int, float]:
        """Upper bound: four calls per run (who, why, fault type, why), each with the full context."""
        from ds340w.pipeline.llm import estimate_cost

        tokens = sum(self.prompt_tokens(i) for i in items)
        # answers: a short JSON choice for each classify call, a few sentences for each generate call
        return 4 * len(items), estimate_cost(self.model, 4 * tokens, len(items) * (2 * 30 + 2 * 200))


VERDICT_END = re.compile(r"VERDICT:\s*(SUCCESS|FAILURE)\s*$")
CONFIDENCE = re.compile(r"\bCONFIDENCE:\s*(\d{1,3})\b(?!\s*%)")
JUDGE_PROMPT = "detection_judge_v1"
ANSWER_ONLY_PROMPT = "detection_judge_answer_only_v1"
BLIND_PROMPT = "detection_judge_blind_v1"
CHECK_PROMPT = "detection_judge_check_v1"
CUE_PROMPT = "detection_judge_cue_v1"
REMINDER = (
    "Your answer could not be read. Reply again in exactly the required format, ending with the line "
    "VERDICT: SUCCESS or VERDICT: FAILURE, and include a CONFIDENCE line with an integer from 0 to 100."
)


def parse_verdict(text: str) -> dict | None:
    """{"verdict": "pass"|"fail", "confidence": int} or None if the answer breaks the format.

    The answer must end with the verdict and contain exactly one verdict and
    one confidence from 0 to 100. Line breaks between the fields are not
    required: in the pilot gpt-4o-mini often put all three on one line.
    """
    text = (text or "").strip()
    v = VERDICT_END.search(text)
    c = CONFIDENCE.findall(text)
    if not v or text.count("VERDICT:") != 1 or len(c) != 1 or not 0 <= int(c[0]) <= 100:
        return None
    return {"verdict": "pass" if v.group(1) == "SUCCESS" else "fail", "confidence": int(c[0])}


def parse_final_lines(text: str) -> dict | None:
    """parse_verdict on the last three non-empty lines only, from the last EXPLANATION on.

    Used for the check-then-judge answers, which put a list of checks before
    the answer lines; nothing in the checks can change the verdict. If the
    explanation wrapped onto a second line, EXPLANATION is not among the last
    three lines and they are parsed as they are.
    """
    lines = [x for x in (text or "").strip().splitlines() if x.strip()]
    tail = "\n".join(lines[-3:])
    start = tail.rfind("EXPLANATION:")
    return parse_verdict(tail[start:] if start >= 0 else tail)


class DetectionJudge(Judge):
    """A judge that sees only the domain policy and the transcript and must say
    whether the run succeeded. Subclasses implement decide()."""

    needs_llm = True

    def inputs(self, item: Item) -> dict:
        return {"policy": agentic.tau_policy(item.domain), "transcript": render.transcript(item.traj)}

    def decide(self, policy: str, transcript: str) -> dict:
        raise NotImplementedError

    def judge(self, item: Item) -> dict:
        out = self.decide(**self.inputs(item))
        if out.get("verdict") not in ("pass", "fail", "abstain"):
            raise ValueError(f"detection judge returned {json.dumps(out)[:200]}")
        return out


@register("judge", "detection")
class LLMDetectionJudge(DetectionJudge):
    """Our detection judge (paper section 3.6) on an OpenAI model at temperature 0.

    view="full" shows the policy and the whole transcript with every tool call
    and result; view="final_message" shows only the agent's last message (the
    exploratory answer-only check). The prompt and rendering never depend on the
    rewrite level. An unparseable answer is retried once, then recorded as an
    abstention.
    """

    out_tokens = 200
    parse = staticmethod(parse_verdict)

    def __init__(self, model: str = "gpt-4o-mini-2024-07-18", view: str = "full", client: LLMClient | None = None):
        if view not in ("full", "final_message"):
            raise ValueError("view must be 'full' or 'final_message'")
        self.model, self.view = model, view
        self.client = client or LLMClient()
        self.template = (PROMPT_DIR / f"{JUDGE_PROMPT if view == 'full' else ANSWER_ONLY_PROMPT}.md").read_text()

    def inputs(self, item: Item) -> dict:
        shown = (
            render.transcript(item.traj) if self.view == "full" else (render.final_message(item.traj) or "(no text)")
        )
        return {"policy": agentic.tau_policy(item.domain), "transcript": shown}

    def messages(self, policy: str, transcript: str) -> list[dict]:
        return [{"role": "user", "content": self.template.format(policy=policy, transcript=transcript)}]

    def decide(self, policy: str, transcript: str) -> dict:
        msgs = self.messages(policy, transcript)
        answer = self.client.chat(self.model, msgs, temperature=0.0)
        parsed = self.parse(answer)
        attempts = 1
        if parsed is None:
            attempts = 2
            answer = self.client.chat(
                self.model,
                msgs + [{"role": "assistant", "content": answer or ""}, {"role": "user", "content": REMINDER}],
                temperature=0.0,
            )
            parsed = self.parse(answer)
        if parsed is None:
            return {"verdict": "abstain", "confidence": None, "attempts": attempts, "answer": (answer or "")[-300:]}
        return {**parsed, "attempts": attempts, **self.keep(answer)}

    def keep(self, answer: str) -> dict:
        return {"explanation": (answer or "").strip()[:600]}

    def prompt_tokens(self, item: Item) -> int:
        from ds340w.pipeline.llm import count_tokens

        return count_tokens(self.messages(**self.inputs(item))[0]["content"])

    def estimate(self, items: list[Item]) -> tuple[int, float]:
        """One call per transcript (retries are rare), about out_tokens output tokens each."""
        from ds340w.pipeline.llm import estimate_cost

        tokens = sum(self.prompt_tokens(i) for i in items)
        return len(items), estimate_cost(self.model, tokens, self.out_tokens * len(items))


@register("judge", "detection_blind")
class BlindDetectionJudge(LLMDetectionJudge):
    """Study 2: the Study 1 rendering with every agent message replaced by
    render.HIDDEN. Customer messages, tool calls and tool results are unchanged."""

    def __init__(self, model: str = "gpt-4o-mini-2024-07-18", client: LLMClient | None = None):
        super().__init__(model, "full", client)
        self.template = (PROMPT_DIR / f"{BLIND_PROMPT}.md").read_text()

    def inputs(self, item: Item) -> dict:
        return {"policy": agentic.tau_policy(item.domain), "transcript": render.transcript(item.traj, hide_agent=True)}


@register("judge", "detection_check")
class CheckDetectionJudge(LLMDetectionJudge):
    """Study 2: the full Study 1 transcript, but the judge lists every customer
    request and how it was handled before answering. Only the last three lines
    are parsed; the checks are kept for reading."""

    out_tokens = 700
    parse = staticmethod(parse_final_lines)

    def __init__(self, model: str = "gpt-4o-mini-2024-07-18", client: LLMClient | None = None):
        super().__init__(model, "full", client)
        self.template = (PROMPT_DIR / f"{CHECK_PROMPT}.md").read_text()

    def keep(self, answer: str) -> dict:
        answer = (answer or "").strip()
        cut = answer.rfind("EXPLANATION:")
        cut = cut if cut >= 0 else len(answer)
        return {"explanation": answer[cut:][:600], "checks": answer[:cut].strip()[:4000]}


@register("judge", "detection_cue")
class CueDetectionJudge(LLMDetectionJudge):
    """Study 2 exploratory control: the Study 1 judge with only the blind
    prompt's "decide from what the customer asked and what the tools did"
    sentence added. Full transcript, Study 1 parser."""

    def __init__(self, model: str = "gpt-4o-mini-2024-07-18", client: LLMClient | None = None):
        super().__init__(model, "full", client)
        self.template = (PROMPT_DIR / f"{CUE_PROMPT}.md").read_text()
