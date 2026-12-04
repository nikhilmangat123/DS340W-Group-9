# Source: τ-bench auto error identification

- Paper: Yao, Shinn, Razavi, Narasimhan. *τ-bench: A Benchmark for
  Tool-Agent-User Interaction in Real-World Domains.* ICLR 2025.
- Repository: https://github.com/sierra-research/tau-bench
- Commit copied from: `59a200c6d575d595120f1cb70fea53cef0632f6b` (2026-03-18)
- License: MIT, copyright (c) 2024 Sierra. See `LICENSE`.

## What was copied

| Here | Upstream path |
|---|---|
| `auto_error_identification.py` | `auto_error_identification.py` (repository root) |

The file is byte-identical to upstream (see `SHA256SUMS`). It is the parent's
LLM judge: given a run that is known to have failed, it asks a model who is at
fault (user, agent or environment) and, for agent faults, what kind of fault
it is. It sits at the repository root, outside the `tau_bench` package, so
`pip install` does not include it. `ds340w/run_parent_judge.py` imports its
`fault_assignment_analysis` and `fault_type_analysis` functions unchanged.
