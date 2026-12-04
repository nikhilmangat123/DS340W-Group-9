"""Sources: where the runs to be judged come from.

Every source yields Item records. ``outcome`` is the ground truth from the
parent's database check: "pass" if the saved reward is 1, else "fail".
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

from ds340w import agentic
from ds340w.pipeline.metrics import is_success
from ds340w.pipeline.registry import register


@dataclass(frozen=True)
class Item:
    item_id: str
    model: str
    domain: str
    task_id: int
    trial: int
    reward: float
    traj: list = field(repr=False, compare=False)
    pair_id: str = ""
    version: str = "original"

    @property
    def outcome(self) -> str:
        return "pass" if is_success(self.reward) else "fail"

    def with_traj(self, traj: list, version: str) -> "Item":
        return replace(self, traj=traj, version=version)


def item_from_run(run: dict, pair_id: str = "") -> Item:
    return Item(item_id=f"{run['model']}/{run['domain']}/{run['task_id']}/{run['trial']}",
                model=run["model"], domain=run["domain"], task_id=run["task_id"], trial=run["trial"],
                reward=run["reward"], traj=run["traj"], pair_id=pair_id)


@register("source", "saved_runs")
class SavedRuns:
    """The authors' saved τ-bench runs, optionally filtered."""

    def __init__(self, model: str | None = None, domain: str | None = None,
                 outcome: str | None = None, limit: int | None = None):
        self.model, self.domain, self.outcome, self.limit = model, domain, outcome, limit

    def items(self) -> list[Item]:
        out = [item_from_run(r) for r in agentic.load_tau_runs(self.model, self.domain) if r["traj"]]
        if self.outcome:
            out = [i for i in out if i.outcome == self.outcome]
        return out[: self.limit] if self.limit else out


@register("source", "matched_pairs")
class MatchedPairs:
    """One pass and one fail of the same task by the same model (agentic.matched_pairs)."""

    def __init__(self, model: str | None = None, domain: str | None = None, limit: int | None = None):
        self.model, self.domain, self.limit = model, domain, limit

    def items(self) -> list[Item]:
        pairs = [p for p in agentic.matched_pairs()
                 if self.model in (None, p.model) and self.domain in (None, p.domain)]
        out = []
        for p in pairs[: self.limit] if self.limit else pairs:
            for trial in (p.pass_trial, p.fail_trial):
                out.append(item_from_run(agentic.get_tau_run(p.model, p.domain, p.task_id, trial), p.pair_id))
        return out


@register("source", "live_runs")
class LiveRuns:
    """Results file written by tau_bench.run.run (for example by run_parent_live.py)."""

    def __init__(self, path: str, model: str, domain: str):
        self.path, self.model, self.domain = Path(path), model, domain

    def items(self) -> list[Item]:
        runs = json.loads(self.path.read_text())
        return [item_from_run({**r, "model": self.model, "domain": self.domain}) for r in runs if r["traj"]]


@register("source", "experiment_pairs")
class ExperimentPairs:
    """The experiment's matched pairs after the exclusions in experiment_data.py.

    subset="pilot" gives the 20 pilot pairs (fixed seed), "all" every kept pair.
    """

    def __init__(self, subset: str = "all"):
        if subset not in ("pilot", "all"):
            raise ValueError("subset must be 'pilot' or 'all'")
        self.subset = subset

    def items(self) -> list[Item]:
        from ds340w import experiment_data

        kept, _ = experiment_data.select_pairs()
        pairs = experiment_data.pilot_pairs(kept) if self.subset == "pilot" else kept
        return [item_from_run(agentic.get_tau_run(p.model, p.domain, p.task_id, t), p.pair_id)
                for p in pairs for t in (p.pass_trial, p.fail_trial)]
