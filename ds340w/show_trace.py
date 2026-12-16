#!/usr/bin/env python3
"""Print a saved τ-bench run turn by turn.

Defaults to the worked example in our presentations: retail task 57, GPT-4o,
trial 2 (the third run), which fails after the agent cancels an order the
customer only wanted cancelled if the refund could go to a gift card.

    python ds340w/show_trace.py
    python ds340w/show_trace.py --model claude-3.5-sonnet --domain airline --task 12 --trial 0

Part of the parent verification.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds340w import agentic  # noqa: E402

LABEL = {"customer": "CUSTOMER", "agent": "AGENT", "tool_call": "TOOL CALL", "tool_result": "TOOL RESULT"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Print a saved τ-bench run turn by turn.")
    ap.add_argument("--model", default="gpt-4o", choices=agentic.TAU_MODELS)
    ap.add_argument("--domain", default="retail", choices=agentic.TAU_DOMAINS)
    ap.add_argument("--task", type=int, default=57)
    ap.add_argument("--trial", type=int, default=2)
    ap.add_argument("--width", type=int, default=100)
    ap.add_argument("--full", action="store_true", help="do not shorten long tool results")
    a = ap.parse_args()

    run = agentic.get_tau_run(a.model, a.domain, a.task, a.trial)
    task = run["info"]["task"]
    print(
        f"{a.model} / {a.domain} / task {a.task} / trial {a.trial}   result: {'PASS' if run['reward'] == 1 else 'FAIL'}"
    )
    print("\nCustomer's hidden instruction:")
    print(textwrap.fill(task.get("instruction", ""), a.width, initial_indent="  ", subsequent_indent="  "))
    writes = [
        x["name"]
        for x in task.get("actions", [])
        if not x["name"].startswith(("find_", "get_", "list_", "calculate", "think"))
    ]
    print(f"Expected database writes: {', '.join(writes) if writes else 'none'}\n")
    for t in agentic.turns(run["traj"]):
        if t["kind"] == "system":
            continue
        text = t["text"]
        if t["kind"] == "tool_result" and not a.full and len(text) > 160:
            text = text[:160] + " ..."
        print(f"[{t['index']:>2}] {LABEL[t['kind']]}")
        print(textwrap.fill(text, a.width, initial_indent="     ", subsequent_indent="     "))
    print(
        "\nAnswer-only view (last agent message):\n"
        + textwrap.fill(agentic.final_agent_message(run["traj"]), a.width, initial_indent="  ", subsequent_indent="  ")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
