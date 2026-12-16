"""Console output shared by the verification scripts, so the recordings look the same.

Shared infrastructure: the study scripts print with the same helpers.
"""

from __future__ import annotations

import csv
from pathlib import Path

from ds340w.agentic import REPO_ROOT

RESULTS_DIR = REPO_ROOT / "results"
WIDTH = 78


def header(title: str, lines: list[str] = ()) -> None:
    print("=" * WIDTH)
    print(title)
    print("=" * WIDTH)
    for s in lines:
        print(f"  {s}")
    if lines:
        print()


def table(cols: list[str], rows: list[list]) -> None:
    cells = [[str(c) for c in cols]] + [[str(v) for v in r] for r in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(cols))]
    fmt = "  " + "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*cells[0]))
    print(fmt.format(*["-" * w for w in widths]))
    for r in cells[1:]:
        print(fmt.format(*r))
    print()


def status(ok: bool, label: str, detail: str = "") -> bool:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label:<46s} {detail}")
    return ok


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path
