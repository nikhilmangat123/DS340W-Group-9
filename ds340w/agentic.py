"""Loaders for the agentic-workflow data (parent papers 2 and 3).

τ-bench (Yao et al., ICLR 2025) gives us saved agent runs where the same task
sometimes passed and sometimes failed. Who&When (Zhang et al., ICML 2025) gives
us annotated multi-agent failures. Both live under ``third_party/``.

Everything here is plain standard library, so it runs in the same environment
as the rest of ``ds340w/`` and does not depend on the current directory.

Part of the parent verification; the three studies load their runs through here too.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TAU_DIR = REPO_ROOT / "third_party" / "tau-bench"
TAU_JUDGE_DIR = REPO_ROOT / "third_party" / "tau-bench-judge"
WW_DIR = REPO_ROOT / "third_party" / "who-and-when"

# (agent model, domain) -> saved trajectory file
TAU_FILES = {
    ("gpt-4o", "retail"): "gpt-4o-retail.json",
    ("gpt-4o", "airline"): "gpt-4o-airline.json",
    ("claude-3.5-sonnet", "retail"): "sonnet-35-new-retail.json",
    ("claude-3.5-sonnet", "airline"): "sonnet-35-new-airline.json",
}
TAU_MODELS = ("gpt-4o", "claude-3.5-sonnet")
TAU_DOMAINS = ("retail", "airline")
WW_SPLITS = ("Hand-Crafted", "Algorithm-Generated")


# --------------------------------------------------------------------------
# τ-bench
# --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _load_tau_file(model: str, domain: str) -> tuple:
    path = TAU_DIR / "historical_trajectories" / TAU_FILES[(model, domain)]
    runs = json.loads(path.read_text())
    for r in runs:
        r["model"], r["domain"] = model, domain
    return tuple(runs)


def load_tau_runs(model: str | None = None, domain: str | None = None) -> list[dict]:
    """Saved τ-bench runs, optionally filtered by agent model and domain.

    Each run has ``task_id``, ``trial``, ``reward`` (1.0 pass / 0.0 fail),
    ``traj`` (the full message list), ``info`` (task annotation and reward
    details) and the added keys ``model`` and ``domain``.
    """
    out = []
    for (m, d) in TAU_FILES:
        if (model is None or m == model) and (domain is None or d == domain):
            out.extend(_load_tau_file(m, d))
    return out


def get_tau_run(model: str, domain: str, task_id: int, trial: int) -> dict:
    for r in _load_tau_file(model, domain):
        if r["task_id"] == task_id and r["trial"] == trial:
            return r
    raise KeyError(f"no run for {model}/{domain} task {task_id} trial {trial}")


def tau_policy(domain: str) -> str:
    """The domain policy text the agent saw (and the judge will see)."""
    return (TAU_DIR / "policies" / f"{domain}.md").read_text()


def turns(traj: list[dict]) -> list[dict]:
    """Flatten a trajectory into turns tagged with what kind of text they are.

    kind is one of: system, customer, agent, tool_call, tool_result. Agent text
    and tool traffic are separate, which is what lets us rewrite only the
    agent's words and check that every tool call and result is unchanged.
    """
    out = []
    for i, m in enumerate(traj):
        role = m.get("role")
        if role == "system":
            out.append({"index": i, "kind": "system", "text": m.get("content") or ""})
        elif role == "user":
            out.append({"index": i, "kind": "customer", "text": m.get("content") or ""})
        elif role == "tool":
            out.append({"index": i, "kind": "tool_result", "text": str(m.get("content"))})
        elif role == "assistant":
            if m.get("content"):
                out.append({"index": i, "kind": "agent", "text": m["content"]})
            for c in m.get("tool_calls") or []:
                fn = c.get("function", {})
                out.append({"index": i, "kind": "tool_call",
                            "text": f"{fn.get('name')}({fn.get('arguments')})"})
    return out


def final_agent_message(traj: list[dict]) -> str:
    """Our definition of "answer-only": the agent's last message to the customer."""
    msgs = [t["text"] for t in turns(traj) if t["kind"] == "agent" and t["text"].strip()]
    return msgs[-1] if msgs else ""


def tool_fingerprint(traj: list[dict]) -> str:
    """SHA-256 over every tool call and tool result, in order.

    Two versions of a run must have the same fingerprint; that is the
    byte-for-byte check behind "only the agent's wording changed".
    """
    h = hashlib.sha256()
    for t in turns(traj):
        if t["kind"] in ("tool_call", "tool_result"):
            h.update(t["kind"].encode() + b"\x00" + t["text"].encode() + b"\x00")
    return h.hexdigest()


def mixed_tasks(model: str | None = None, domain: str | None = None) -> dict:
    """Task/model combinations with at least one passing and one failing trial.

    Returns {(model, domain, task_id): {"pass": [trials], "fail": [trials]}}.
    """
    by = defaultdict(lambda: {"pass": [], "fail": []})
    for r in load_tau_runs(model, domain):
        by[(r["model"], r["domain"], r["task_id"])]["pass" if r["reward"] == 1 else "fail"].append(r["trial"])
    return {k: {o: sorted(v[o]) for o in v} for k, v in by.items() if v["pass"] and v["fail"]}


@dataclass(frozen=True)
class MatchedPair:
    """One success and one failure of the same task by the same agent model."""
    model: str
    domain: str
    task_id: int
    pass_trial: int
    fail_trial: int

    @property
    def pair_id(self) -> str:
        return f"{self.model}/{self.domain}/{self.task_id}"


def matched_pairs() -> list[MatchedPair]:
    """One matched pair per mixed task/model combination.

    Rule: the lowest-numbered passing trial and the lowest-numbered failing
    trial. Deterministic, so the manifest can be rebuilt exactly.
    """
    pairs = [MatchedPair(m, d, t, v["pass"][0], v["fail"][0])
             for (m, d, t), v in mixed_tasks().items()]
    return sorted(pairs, key=lambda p: (TAU_MODELS.index(p.model), TAU_DOMAINS.index(p.domain), p.task_id))


# --------------------------------------------------------------------------
# Who&When
# --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _load_ww_split(split: str) -> tuple:
    files = sorted((WW_DIR / split).glob("*.json"), key=lambda p: int(p.stem))
    out = []
    for f in files:
        r = json.loads(f.read_text())
        r["file"], r["split"] = f.name, split
        r["mistake_step"] = int(r["mistake_step"])  # stored as a string upstream
        out.append(r)
    return tuple(out)


def load_whowhen(split: str | None = None) -> list[dict]:
    """Who&When failure logs. ``mistake_step`` indexes ``history`` from 0."""
    return [r for s in WW_SPLITS if split in (None, s) for r in _load_ww_split(s)]


def ww_speaker(record: dict, step: int) -> str:
    """Agent speaking at a step: ``name`` in the generated logs, ``role`` in the
    hand-crafted ones, where roles look like "Orchestrator (thought)"."""
    h = record["history"][step]
    who = h.get("name") or h.get("role") or ""
    return who.split(" (")[0]


# --------------------------------------------------------------------------
# integrity
# --------------------------------------------------------------------------

def checksum_failures(folder: Path) -> list[str]:
    """Files under ``folder`` whose SHA-256 no longer matches SHA256SUMS."""
    bad = []
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        p = folder / name.strip()
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            bad.append(name.strip())
    return bad
