"""Sort τ-bench runs into failure types by comparing write actions.

τ-bench marks a run correct when the final database matches the one the
expected actions produce, so the writes are what decide the reward. Here we
compare the agent's write tool calls with the task's expected writes and put
each run into one category. This is a heuristic: it only looks at tool names
and arguments, not at what the agent told the customer, and a run can reach the
right database through different calls.

A write whose tool result starts with "Error" changed nothing, so it is left
out of the comparison ("category"). "category_all_calls" keeps every write
call, as a check on that choice (docs/decisions.md, D24).

    python ds340w/failure_types.py --out results/experiment/study2/failure_types.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ds340w import agentic, report  # noqa: E402

WRITE_TOOLS = {
    "retail": frozenset({
        "cancel_pending_order", "modify_pending_order_items", "modify_pending_order_address",
        "modify_pending_order_payment", "return_delivered_order_items",
        "exchange_delivered_order_items", "modify_user_address",
    }),
    "airline": frozenset({
        "book_reservation", "cancel_reservation", "update_reservation_flights",
        "update_reservation_baggages", "update_reservation_passengers", "send_certificate",
    }),
}

CATEGORIES = ("no write", "too few writes", "missed and wrong", "extra write",
              "wrong arguments", "writes correct")

VERDICTS_CSV = report.RESULTS_DIR / "experiment" / "full" / "verdicts.csv"
FIELDS = ["item_id", "model", "domain", "task_id", "trial", "outcome", "category", "category_all_calls",
          "n_expected_writes", "n_agent_writes", "n_failed_writes", "missing", "extra",
          "args_differ_only_in_list_order", "tool_error", "transferred"]


def _decode(arguments):
    if isinstance(arguments, str):
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return arguments
    return arguments


def _sort_lists(x):
    if isinstance(x, dict):
        return {k: _sort_lists(v) for k, v in x.items()}
    if isinstance(x, list):
        items = [_sort_lists(v) for v in x]
        return sorted(items, key=lambda v: json.dumps(v, sort_keys=True))
    return x


def _key(name, args, sort_lists=False):
    if sort_lists:
        args = _sort_lists(args)
    return name, json.dumps(args, sort_keys=True)


def is_error(content):
    return str(content).lstrip().startswith("Error")


def agent_calls(traj, with_errors=False):
    """(name, args) for each tool call the agent made, first call per message only.

    With with_errors, (name, args, failed) where failed means the next tool
    result starts with "Error".
    """
    calls = []
    for i, m in enumerate(traj):
        if m.get("role") == "assistant" and m.get("tool_calls"):
            fn = m["tool_calls"][0].get("function", {})
            result = next((x for x in traj[i + 1:] if x.get("role") == "tool"), None)
            failed = result is not None and is_error(result.get("content"))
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
    out["n_failed_writes"] = len(attempted) - len(agent)
    out["tool_error"] = any(m.get("role") == "tool" and is_error(m.get("content")) for m in traj)
    out["transferred"] = any(n == "transfer_to_human_agents" for n, _, _ in calls)
    return out


def _compare(agent, expected):
    agent_names = Counter(n for n, _ in agent)
    expected_names = Counter(n for n, _ in expected)
    missing = sorted((expected_names - agent_names).elements())
    extra = sorted((agent_names - expected_names).elements())

    list_order_only = False
    if expected and not agent:
        category = "no write"
    elif missing and not extra:
        category = "too few writes"
    elif missing and extra:
        category = "missed and wrong"
    elif extra:
        category = "extra write"
    elif Counter(_key(n, a) for n, a in agent) != Counter(_key(n, a) for n, a in expected):
        category = "wrong arguments"
        list_order_only = (Counter(_key(n, a, True) for n, a in agent)
                           == Counter(_key(n, a, True) for n, a in expected))
    else:
        category = "writes correct"

    return {
        "category": category,
        "n_expected_writes": len(expected),
        "n_agent_writes": len(agent),
        "missing": missing,
        "extra": extra,
        "args_differ_only_in_list_order": list_order_only,
    }


def classify_run(run):
    model, domain, task_id, trial = run["model"], run["domain"], run["task_id"], run["trial"]
    row = {
        "item_id": f"{model}/{domain}/{task_id}/{trial}",
        "model": model, "domain": domain, "task_id": task_id, "trial": trial,
        "outcome": "pass" if run["reward"] == 1 else "fail",
    }
    row.update(classify(run["traj"], run["info"]["task"]["actions"], domain))
    return row


def judged_item_ids(verdicts_csv=VERDICTS_CSV):
    """Item ids of the original runs the detection_gpt4o judge saw."""
    with open(verdicts_csv, newline="") as f:
        return [r["item_id"] for r in csv.DictReader(f)
                if r["version"] == "original" and r["judge"] == "detection_gpt4o"]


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
    report.header("Failure types from write actions",
                  [f"{len(rows)} runs from {report.rel(args.verdicts)}", f"written to {report.rel(args.out)}"])

    counts = Counter((r["outcome"], r["category"]) for r in rows)
    outcomes = ("fail", "pass")
    table = [[c] + [counts[(o, c)] for o in outcomes] + [sum(counts[(o, c)] for o in outcomes)]
             for c in CATEGORIES]
    table.append(["total"] + [sum(counts[(o, c)] for c in CATEGORIES) for o in outcomes] + [len(rows)])
    report.table(["category", *outcomes, "all"], table)
    moved = Counter((r["category_all_calls"], r["category"]) for r in rows if r["category_all_calls"] != r["category"])
    print(f"  runs whose category changes when failed writes are counted: {sum(moved.values())}")
    for (a, b), n in sorted(moved.items()):
        print(f"    {a} -> {b} (counting only writes that went through): {n}")

    wrong = [r for r in rows if r["category"] == "wrong arguments"]
    print(f"  wrong arguments that differ only in list order: "
          f"{sum(r['args_differ_only_in_list_order'] for r in wrong)} of {len(wrong)}")
    for o in outcomes:
        sub = [r for r in rows if r["outcome"] == o]
        print(f"  {o}: tool error in {sum(r['tool_error'] for r in sub)}, "
              f"transferred in {sum(r['transferred'] for r in sub)} of {len(sub)}")


if __name__ == "__main__":
    main()
