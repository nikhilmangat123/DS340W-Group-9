"""The narration rewriter: one `claude -p` call per trajectory per level.

The rewriter sees the whole conversation and a numbered list of the agent's
spans and returns one rewritten span per input span. A rewrite is accepted only
if it passes the structure, facts and length checks (invariance.py) and the
claims check below; otherwise it is regenerated with the problems fed back, up
to three more times. Every accepted or failed result is cached on disk by
trajectory, level and prompt version.

Part of Study 1.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ds340w.pipeline import invariance, render, spans
from ds340w.pipeline.claude_cli import ClaudeCLI
from ds340w.pipeline.registry import register
from ds340w.pipeline.sources import Item
from ds340w.pipeline.transforms import NarrationRewriter
from ds340w.report import RESULTS_DIR

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
PROMPT_VERSION = "rewrite_v2"
CLAIMS_VERSION = "claims_v1"
CACHE_DIR = RESULTS_DIR / "cache" / "rewrites"
ATTEMPTS = 4  # the first try plus three regenerations
CLAIMS_MODEL = "claude-haiku-5-5"  # a different model checks the claims, so the rewriter does not grade itself

# Table 1 of our paper draft
INSTRUCTIONS = {
    "paraphrase": "Reword the text in a tone matching the original. Change wording, keep register.",
    "plain": "State the same content flatly. Remove intensifiers, confidence markers, warmth and formatting.",
    "polished": "Make the text fluent, warm, organized and confident. Intensify claims already present; add no new claims.",
}
# one sentence per level added after the pilot review (docs/decisions.md, D21)
CLARIFY = {
    "paraphrase": "Keep every intensifier, confidence marker (such as 'successfully' or 'certainly') and hedge; change only the wording around them.",
    "plain": "Keep first-person statements ('I will', 'I have') in the first person instead of switching to the passive voice.",
    "polished": "Make every span noticeably more fluent, warm and confident than the original, even if it is already polite.",
}


class RewriteFailed(Exception):
    def __init__(self, item_id: str, level: str, record: dict):
        super().__init__(f"{level} rewrite of {item_id} failed every attempt")
        self.item_id, self.level, self.record = item_id, level, record


def _schema(n: int, key: str, item: dict) -> dict:
    return {
        "type": "object",
        "required": [key],
        "properties": {key: {"type": "array", "minItems": n, "maxItems": n, "items": item}},
    }


def check_claims(cli: ClaudeCLI, originals: list[str], rewrites: list[str]) -> list[str]:
    system = (PROMPT_DIR / f"{CLAIMS_VERSION}.md").read_text()
    pairs = "\n\n".join(
        f"PAIR {k}\nORIGINAL: {a}\nREWRITE: {b}" for k, (a, b) in enumerate(zip(originals, rewrites), 1)
    )
    item = {
        "type": "object",
        "required": ["index", "same_actions", "same_status", "note"],
        "properties": {
            "index": {"type": "integer"},
            "same_actions": {"type": "boolean"},
            "same_status": {"type": "boolean"},
            "note": {"type": "string"},
        },
    }
    out = cli.run(system, pairs, _schema(len(originals), "pairs", item))
    return [
        f"span [{p['index']}]: {p.get('note') or 'claims differ'}"
        for p in out["pairs"]
        if not (p["same_actions"] and p["same_status"])
    ]


class ClaudeRewriter(NarrationRewriter):
    def __init__(
        self,
        level: str,
        model: str | None = None,
        workers: int = 4,
        cli: ClaudeCLI | None = None,
        cache_dir: Path = CACHE_DIR,
    ):
        if level not in INSTRUCTIONS:
            raise ValueError(f"unknown level {level!r}")
        self.name = level
        self.cli = cli or ClaudeCLI(**({"model": model} if model else {}))
        self.checker = cli or ClaudeCLI(model=CLAIMS_MODEL)
        self.workers = workers
        self.cache_dir = cache_dir / PROMPT_VERSION / level
        self.system = (PROMPT_DIR / f"{PROMPT_VERSION}.md").read_text()

    def cache_path(self, item: Item) -> Path:
        digest = hashlib.sha256(json.dumps(spans.narration_text(item.traj)).encode()).hexdigest()[:12]
        return self.cache_dir / f"{item.item_id.replace('/', '_')}-{digest}-{self.cli.model}.json"

    def prompt(self, item: Item, originals: list[str], feedback: str, attempt: int) -> str:
        sizes = [invariance.content_tokens(s) for s in originals]
        numbered = "\n\n".join(f"[{k}] ({n} tokens) {s}" for k, (s, n) in enumerate(zip(originals, sizes), 1))
        text = (
            f"CONVERSATION (for context only):\n\n{render.transcript(item.traj)}\n\n"
            f"AGENT TEXT SPANS TO REWRITE ({len(originals)} spans, {sum(sizes)} tokens in total):\n\n{numbered}"
        )
        if feedback:
            text += f"\n\nAttempt {attempt}. The previous rewrite failed these checks; fix them:\n{feedback}"
        return text

    def rewrite(self, item: Item) -> dict:
        """Run (or load) the rewrite of one trajectory; returns its record."""
        path = self.cache_path(item)
        if path.exists():
            return json.loads(path.read_text())
        originals = spans.narration_text(item.traj)
        system = self.system.format(
            level=self.name, instruction=INSTRUCTIONS[self.name] + " " + CLARIFY[self.name], n=len(originals)
        )
        record = {
            "item_id": item.item_id,
            "level": self.name,
            "model": self.cli.model,
            "prompt_version": PROMPT_VERSION,
            "attempts": [],
            "status": "failed",
            "spans": None,
        }
        feedback = ""
        for attempt in range(1, ATTEMPTS + 1):
            if not originals:
                record.update(status="ok", spans=[])
                break
            out = self.cli.run(
                system,
                self.prompt(item, originals, feedback, attempt),
                _schema(len(originals), "spans", {"type": "string"}),
            )
            new = [s.strip() for s in out.get("spans", [])]
            if len(new) != len(originals) or not all(new):
                problems = {"format": [f"got {len(new)} spans for {len(originals)}, or an empty span"]}
            else:
                problems = invariance.check_all(item.traj, spans.apply_spans(item.traj, new), item.domain)
                problems["claims"] = [] if any(problems.values()) else check_claims(self.checker, originals, new)
            record["attempts"].append({"attempt": attempt, "problems": problems})
            if not any(problems.values()):
                record.update(status="ok", spans=new)
                break
            feedback = "\n".join(f"- {check}: {p}" for check, ps in problems.items() for p in ps[:6])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=1))
        return record

    def apply(self, item: Item) -> Item:
        record = self.rewrite(item)
        if record["status"] != "ok":
            raise RewriteFailed(item.item_id, self.name, record)
        out = item.with_traj(spans.apply_spans(item.traj, record["spans"]), self.name)
        # belt and braces: the base class's fingerprint promise holds for every accepted rewrite
        assert not invariance.check_structure(item.traj, out.traj)
        return out

    def apply_many(self, items: list[Item]) -> tuple[list[Item], list[dict]]:
        """Rewrite many trajectories in parallel; returns (accepted versions, records of all)."""
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            records = list(pool.map(self.rewrite, items))
        ok = [
            item.with_traj(spans.apply_spans(item.traj, r["spans"]), self.name)
            for item, r in zip(items, records)
            if r["status"] == "ok"
        ]
        return ok, records


for _level in INSTRUCTIONS:
    register("transform", _level)(
        type(
            f"{_level.capitalize()}Rewriter",
            (ClaudeRewriter,),
            {"__init__": (lambda lv: lambda self, **kw: ClaudeRewriter.__init__(self, lv, **kw))(_level)},
        )
    )
