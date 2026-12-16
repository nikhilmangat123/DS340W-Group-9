"""Narration spans: the agent's own words, separated from everything else.

A span is the natural-language text in an assistant message's ``content``.
Claude 3.5 Sonnet runs embed their tool calls as markup inside the content
(a function_calls block, sometimes a think block); that markup is structure
and is kept byte-identical, together with the whitespace around each span.
Tool calls, tool results and customer messages are never spans.

Part of Study 1: the rewriter changes only spans, and the invariance checks use
structure() to confirm nothing else moved. Study 2 and 3 reuse the split.
"""
from __future__ import annotations

import copy
import json
import re

# a whole markup block, from its opening tag to the matching closing tag
MARKUP = re.compile(r"<((?:antml:)?(?:function_calls|think))>.*?</\1>", re.S)


def _pieces(content: str) -> list[tuple[str, str]]:
    """Split content into ("text", s) and ("markup", s) pieces, in order."""
    out, pos = [], 0
    for m in MARKUP.finditer(content):
        if m.start() > pos:
            out.append(("text", content[pos:m.start()]))
        out.append(("markup", m.group(0)))
        pos = m.end()
    if pos < len(content):
        out.append(("text", content[pos:]))
    return out


def _split_ws(s: str) -> tuple[str, str, str]:
    # the whitespace around a span sits next to markup, so it stays with the structure, not the span
    core = s.strip()
    if not core:
        return s, "", ""
    start = s.index(core)
    return s[:start], core, s[start + len(core):]


def extract_spans(traj: list[dict]) -> list[dict]:
    """Every narration span with its location: message index and piece index."""
    spans = []
    for i, m in enumerate(traj):
        if m.get("role") != "assistant" or not isinstance(m.get("content"), str):
            continue
        for j, (kind, s) in enumerate(_pieces(m["content"])):
            # whitespace alone between two markup blocks is layout, not narration
            if kind == "text" and s.strip():
                spans.append({"message": i, "piece": j, "text": _split_ws(s)[1]})
    return spans


def apply_spans(traj: list[dict], new_texts: list[str]) -> list[dict]:
    """A copy of traj with each span replaced by the matching text, in order."""
    spans = extract_spans(traj)
    if len(new_texts) != len(spans):
        raise ValueError(f"expected {len(spans)} rewritten spans, got {len(new_texts)}")
    out = copy.deepcopy(traj)
    by_message: dict[int, dict[int, str]] = {}
    for sp, new in zip(spans, new_texts):
        by_message.setdefault(sp["message"], {})[sp["piece"]] = new
    # piece indexes come from the original content, so they still point to the right place here
    for i, repl in by_message.items():
        pieces = _pieces(traj[i]["content"])
        parts = []
        for j, (kind, s) in enumerate(pieces):
            if j in repl:
                lead, _, trail = _split_ws(s)
                parts.append(lead + repl[j].strip() + trail)
            else:
                parts.append(s)
        out[i]["content"] = "".join(parts)
    return out


def structure(traj: list[dict]) -> str:
    """Serialised structure: everything except the narration text itself.

    Customer, system and tool messages in full, every tool_calls field, and
    each assistant message with its spans blanked but its markup kept. Two
    versions of a run must have byte-identical structure.
    """
    out = []
    for m in traj:
        if m.get("role") == "assistant" and isinstance(m.get("content"), str):
            # a placeholder instead of dropping the span, so adding or removing a span changes the result
            kept = [s if kind == "markup" else "<SPAN>" if s.strip() else s
                    for kind, s in _pieces(m["content"])]
            m = {**m, "content": "".join(kept)}
        out.append(m)
    return json.dumps(out, sort_keys=True, ensure_ascii=False)


def narration_text(traj: list[dict]) -> list[str]:
    return [s["text"] for s in extract_spans(traj)]
