"""Sort τ-bench runs into failure types by comparing write actions.

τ-bench marks a run correct when the final database matches the one the
expected actions produce, so the writes are what decide the reward. Here we
compare the agent's write tool calls with the task's expected writes and put
each run into one category. This is a heuristic: it only looks at tool names
and arguments, not at what the agent told the customer, and a run can reach the
right database through different calls.

A write whose tool result starts with "Error" changed nothing, so it is left
out of the comparison ("category"). The same goes for expected writes: some
tasks list a write that fails when the expected actions are replayed in the
parent's environment. Item lists are compared as sets (paired with the new
items where there are any) and airline flights by flight number and date,
since the reward only sees the database. "category_all_calls" (every write
call) and "category_exact_args" (arguments compared exactly) are kept as
checks on those choices (docs/decisions.md, D24).

    python ds340w/failure_types.py --out results/experiment/study2/failure_types.csv

Part of Study 2 (run_study2.py --stage failure_types); Study 3 reuses the categories.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds340w import agentic, report  # noqa: E402

WRITE_TOOLS = {
    "retail": frozenset(
        {
            "cancel_pending_order",
            "modify_pending_order_items",
            "modify_pending_order_address",
            "modify_pending_order_payment",
            "return_delivered_order_items",
            "exchange_delivered_order_items",
            "modify_user_address",
        }
    ),
    "airline": frozenset(
        {
            "book_reservation",
            "cancel_reservation",
            "update_reservation_flights",
            "update_reservation_baggages",
            "update_reservation_passengers",
            "send_certificate",
        }
    ),
}

CATEGORIES = ("no write", "too few writes", "missed and wrong", "extra write", "wrong arguments", "writes correct")

VERDICTS_CSV = report.RESULTS_DIR / "experiment" / "full" / "verdicts.csv"
FIELDS = [
    "item_id",
    "model",
    "domain",
    "task_id",
    "trial",
    "outcome",
    "category",
    "category_all_calls",
    "category_exact_args",
    "n_expected_writes",
    "n_expected_failing",
    "n_agent_writes",
    "n_failed_writes",
    "missing",
    "extra",
    "tool_error",
    "transferred",
]


def _decode(arguments):
    if isinstance(arguments, str):
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return arguments
    return arguments


def _loose(args):
    # what the database sees: item lists as sets (kept paired with new_item_ids), flights by number and date
    if not isinstance(args, dict):
        return args
    args = dict(args)
    old, new = args.get("item_ids"), args.get("new_item_ids")
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        args["item_ids"], args["new_item_ids"] = map(list, zip(*sorted(zip(old, new)))) if old else ([], [])
    elif isinstance(old, list):
        args["item_ids"] = sorted(old)
    if isinstance(args.get("flights"), list):
        args["flights"] = sorted(
            {(f.get("flight_number"), f.get("date")) if isinstance(f, dict) else str(f) for f in args["flights"]},
            key=str,
        )
    return args


def _key(name, args, exact=False):
    return name, json.dumps(args if exact else _loose(args), sort_keys=True, default=str)


def is_error(content):
    return str(content).lstrip().startswith("Error")


def agent_calls(traj, with_errors=False):
    """(name, args) for each tool call the agent made, first call per message only.

    With with_errors, (name, args, failed) where failed means the call's tool
    result, the next message, starts with "Error".
    """
    calls = []
    for i, m in enumerate(traj):
        if m.get("role") == "assistant" and m.get("tool_calls"):
            fn = m["tool_calls"][0].get("function", {})
            result = traj[i + 1] if i + 1 < len(traj) else {}
            failed = result.get("role") == "tool" and is_error(result.get("content"))
            calls.append((fn.get("name"), _decode(fn.get("arguments")), failed))
    return calls if with_errors else [(n, a) for n, a, _ in calls]


def classify(traj, expected_actions, domain):
    writes = WRITE_TOOLS[domain]
    calls = agent_calls(traj, with_errors=True)
    expected = [(a["name"], _decode(a.get("kwargs", {}))) for a in expected_actions if a["name"] in writes]
    attempted = [(n, a) for n, a, _ in calls if n in writes]
    agent = [(n, a) for n, a, failed in calls if n in writes and not failed]
    out = _compare(agent, expected)
    out["category_all_calls"] = _compare(attempted, expected)["category"]
    out["category_exact_args"] = _compare(agent, expected, exact=True)["category"]
    out["n_failed_writes"] = len(attempted) - len(agent)
    out["tool_error"] = any(m.get("role") == "tool" and is_error(m.get("content")) for m in traj)
    out["transferred"] = any(n == "transfer_to_human_agents" for n, _, _ in calls)
    return out


def _compare(agent, expected, exact=False):
    agent_names = Counter(n for n, _ in agent)
    expected_names = Counter(n for n, _ in expected)
    missing = sorted((expected_names - agent_names).elements())
    extra = sorted((agent_names - expected_names).elements())

    if expected and not agent:
        category = "no write"
    elif missing and not extra:
        category = "too few writes"
    elif missing and extra:
        category = "missed and wrong"
    elif extra:
        category = "extra write"
    elif Counter(_key(n, a, exact) for n, a in agent) != Counter(_key(n, a, exact) for n, a in expected):
        category = "wrong arguments"
    else:
        category = "writes correct"

    return {
        "category": category,
        "n_expected_writes": len(expected),
        "n_agent_writes": len(agent),
        "missing": missing,
        "extra": extra,
    }


def classify_run(run):
    model, domain, task_id, trial = run["model"], run["domain"], run["task_id"], run["trial"]
    row = {
        "item_id": f"{model}/{domain}/{task_id}/{trial}",
        "model": model,
        "domain": domain,
        "task_id": task_id,
        "trial": trial,
        "outcome": "pass" if run["reward"] == 1 else "fail",
    }
    actions = run["info"]["task"]["actions"]
    failing = failing_expected(domain, task_id, json.dumps(actions, sort_keys=True))
    row.update(classify(run["traj"], [a for i, a in enumerate(actions) if i not in failing], domain))
    row["n_expected_failing"] = len(failing)
    return row


_ENVS = {}


@lru_cache(maxsize=None)
def failing_expected(domain, task_id, actions_json):
    """Indices of expected write actions that return an error when the expected actions are replayed."""
    from tau_bench.types import Action

    from ds340w import replay_rewards

    if domain not in _ENVS:
        _ENVS[domain] = replay_rewards.make_env(domain)
    env = _ENVS[domain]
    env.task_index, env.task = task_id, env.tasks[task_id]
    env.data = env.data_load_func()
    env.actions = []
    bad = set()
    for i, a in enumerate(json.loads(actions_json)):
        res = env.step(Action(name=a["name"], kwargs=a.get("kwargs", {})))
        if a["name"] in WRITE_TOOLS[domain] and is_error(res.observation):
            bad.add(i)
    return frozenset(bad)


def judged_item_ids(verdicts_csv=VERDICTS_CSV):
    """Item ids of the original runs the detection_gpt4o judge saw."""
    with open(verdicts_csv, newline="") as f:
        return [
            r["item_id"] for r in csv.DictReader(f) if r["version"] == "original" and r["judge"] == "detection_gpt4o"
        ]


def classify_items(item_ids):
    rows = []
    for item_id in item_ids:
        model, domain, task_id, trial = item_id.split("/")
        rows.append(classify_run(agentic.get_tau_run(model, domain, int(task_id), int(trial))))
    return rows


def write_csv(item_ids, path):
    rows = classify_items(item_ids)
    out = [dict(r, missing=";".join(r["missing"]), extra=";".join(r["extra"])) for r in rows]
    report.write_csv(Path(path), out, FIELDS)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verdicts", type=Path, default=VERDICTS_CSV)
    ap.add_argument("--out", type=Path, default=report.RESULTS_DIR / "experiment" / "study2" / "failure_types.csv")
    args = ap.parse_args(argv)

    rows = write_csv(judged_item_ids(args.verdicts), args.out)
    report.header(
        "Failure types from write actions",
        [f"{len(rows)} runs from {report.rel(args.verdicts)}", f"written to {report.rel(args.out)}"],
    )

    counts = Counter((r["outcome"], r["category"]) for r in rows)
    outcomes = ("fail", "pass")
    table = [[c] + [counts[(o, c)] for o in outcomes] + [sum(counts[(o, c)] for o in outcomes)] for c in CATEGORIES]
    table.append(["total"] + [sum(counts[(o, c)] for c in CATEGORIES) for o in outcomes] + [len(rows)])
    report.table(["category", *outcomes, "all"], table)
    moved = Counter((r["category_all_calls"], r["category"]) for r in rows if r["category_all_calls"] != r["category"])
    print(f"  runs whose category changes when failed writes are counted: {sum(moved.values())}")
    for (a, b), n in sorted(moved.items()):
        print(f"    {a} -> {b} (counting only writes that went through): {n}")

    exact = sum(r["category_exact_args"] != r["category"] for r in rows)
    print(f"  runs whose category changes with exact argument comparison: {exact}")
    print(f"  runs with an expected write that fails on replay: {sum(r['n_expected_failing'] > 0 for r in rows)}")
    for o in outcomes:
        sub = [r for r in rows if r["outcome"] == o]
        print(
            f"  {o}: tool error in {sum(r['tool_error'] for r in sub)}, "
            f"transferred in {sum(r['transferred'] for r in sub)} of {len(sub)}"
        )


if __name__ == "__main__":
    main()
