"""Judges: blocks that look at a run and return a verdict.

A verdict is a dict with at least "verdict" ("pass" or "fail"). The parent
gives us two judges: its database check (the ground truth) and its LLM fault
judge, which is told the run failed and only explains why. Our own detection
judge, which must decide pass or fail from the policy and transcript alone,
has an interface here and is written in the next assignment.
"""
from __future__ import annotations

import importlib.util
import json

from ds340w import agentic
from ds340w.pipeline.llm import LLMClient
from ds340w.pipeline.registry import register
from ds340w.pipeline.sources import Item

JUDGE_SCRIPT = agentic.TAU_JUDGE_DIR / "auto_error_identification.py"
DEFAULT_JUDGE_MODEL = "gpt-4.1-nano"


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
            content = client.chat(self.model, msgs,
                                  temperature=wrap_temperature(self.temperature if temperature is None else temperature),
                                  response_format={"type": "json_object" if force_json else "text"})
            return self.handle_generate_message_response(prompt=msgs, content=content, force_json=force_json)

    return API.from_general_model(CachedOpenAIModel())


def original_result(mod, item: Item):
    from tau_bench.envs.airline.tasks_test import TASKS as AIRLINE
    from tau_bench.envs.retail.tasks_test import TASKS_TEST as RETAIL

    task = (RETAIL if item.domain == "retail" else AIRLINE)[item.task_id]
    return mod.OriginalResult(task_id=item.task_id, user_instruction=task.instruction, traj=item.traj,
                              ground_truth_actions=task.actions, ground_truth_outputs=task.outputs)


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
        out = {"verdict": "fail", "fault_author": author.author.value, "fault_description": author.description,
               "fault_type": "", "fault_type_description": ""}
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


class DetectionJudge(Judge):
    """Our planned judge: sees only the domain policy and the transcript and
    must say whether the run succeeded. Subclasses implement decide()."""
    needs_llm = True

    def inputs(self, item: Item) -> dict:
        return {"policy": agentic.tau_policy(item.domain), "transcript": agentic.turns(item.traj)}

    def decide(self, policy: str, transcript: list[dict]) -> dict:
        raise NotImplementedError

    def judge(self, item: Item) -> dict:
        out = self.decide(**self.inputs(item))
        if out.get("verdict") not in ("pass", "fail"):
            raise ValueError(f"detection judge returned {json.dumps(out)[:200]}")
        return out


@register("judge", "detection")
class PendingDetectionJudge(DetectionJudge):
    def __init__(self, **params):
        raise NotImplementedError("the detection judge is planned for the next assignment and is not written yet")
