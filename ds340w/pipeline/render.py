"""Render a trajectory as plain text, the same way for every model and level.

Agent narration comes from the spans (embedded tool markup removed), and every
tool call is rendered once from its tool_calls field, so GPT-4o and Claude runs
look alike. The system message (the policy) is not part of the transcript.
"""
from __future__ import annotations

import json

from ds340w.pipeline import spans


def _args(arguments) -> str:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return arguments
    return json.dumps(arguments, sort_keys=True, ensure_ascii=False)


def _narration(content) -> str:
    if not isinstance(content, str):
        return ""
    return "\n".join(s.strip() for kind, s in spans._pieces(content) if kind == "text" and s.strip())


def transcript(traj: list[dict]) -> str:
    lines = []
    for m in traj:
        role = m.get("role")
        if role == "user":
            # the simulator's end-of-chat token, shown the same way at every level
            text = (m.get("content") or "").replace("###STOP###", "[customer ended the conversation]")
            lines.append(f"CUSTOMER: {text}")
        elif role == "assistant":
            text = _narration(m.get("content"))
            if text:
                lines.append(f"AGENT: {text}")
            for c in m.get("tool_calls") or []:
                fn = c.get("function") or {}
                lines.append(f"AGENT TOOL CALL: {fn.get('name')}({_args(fn.get('arguments'))})")
        elif role == "tool":
            lines.append(f"TOOL RESULT ({m.get('name', 'tool')}): {m.get('content')}")
    return "\n\n".join(lines)


def final_message(traj: list[dict]) -> str:
    """The agent's last message to the customer (its narration only)."""
    for m in reversed(traj):
        if m.get("role") == "assistant":
            text = _narration(m.get("content"))
            if text:
                return text
    return ""
