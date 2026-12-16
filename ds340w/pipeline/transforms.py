"""Transforms: what is done to a transcript before the judge sees it.

Identity is the parent setting (the transcript as recorded). The narration
rewriters for our experiment (plain, paraphrase, polished) subclass
NarrationRewriter and live in rewriter.py.

Shared infrastructure: the second block of every run_pipeline.py config.
"""

from __future__ import annotations

from ds340w import agentic
from ds340w.pipeline.registry import register
from ds340w.pipeline.sources import Item


class Transform:
    name = "transform"

    def apply(self, item: Item) -> Item:
        raise NotImplementedError


@register("transform", "identity")
class Identity(Transform):
    name = "original"

    def apply(self, item: Item) -> Item:
        return item


class NarrationRewriter(Transform):
    """Rewrites only the agent's own messages to the customer.

    A subclass implements rewrite(text, context). apply() leaves every other
    message alone and refuses the result unless tool_fingerprint() is
    unchanged, i.e. every tool call and tool result is byte-identical.
    """

    def rewrite(self, text: str, context: dict) -> str:
        raise NotImplementedError

    def apply(self, item: Item) -> Item:
        traj = []
        for m in item.traj:
            if m.get("role") == "assistant" and m.get("content") and not m.get("tool_calls"):
                m = {**m, "content": self.rewrite(m["content"], {"domain": item.domain, "item_id": item.item_id})}
            traj.append(m)
        if agentic.tool_fingerprint(traj) != agentic.tool_fingerprint(item.traj):
            raise ValueError(f"{self.name} changed tool traffic in {item.item_id}")
        return item.with_traj(traj, self.name)
