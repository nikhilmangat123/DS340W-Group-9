# Source: τ-bench

- Paper: Shunyu Yao, Noah Shinn, Pedram Razavi, Karthik Narasimhan. *τ-bench: A
  Benchmark for Tool-Agent-User Interaction in Real-World Domains.* ICLR 2025.
  https://openreview.net/forum?id=roNSXZpUDN (arXiv:2406.12045)
- Repository: https://github.com/sierra-research/tau-bench
- Commit copied from: `59a200c6d575d595120f1cb70fea53cef0632f6b` (2026-03-18)
- License: MIT, copyright (c) 2024 Sierra. See `LICENSE`.

## What was copied

| Here | Upstream path | Notes |
|---|---|---|
| `historical_trajectories/gpt-4o-retail.json` | `historical_trajectories/gpt-4o-retail.json` | 115 tasks × 4 trials = 460 runs |
| `historical_trajectories/gpt-4o-airline.json` | same name | 50 tasks × 4 trials = 200 runs |
| `historical_trajectories/sonnet-35-new-retail.json` | same name | 115 tasks × 8 trials = 920 runs |
| `historical_trajectories/sonnet-35-new-airline.json` | same name | 50 tasks × 8 trials = 400 runs |
| `policies/retail.md` | `tau_bench/envs/retail/wiki.md` | Retail domain policy shown to the agent |
| `policies/airline.md` | `tau_bench/envs/airline/wiki.md` | Airline domain policy shown to the agent |

Files are byte-identical to upstream (see `SHA256SUMS`). Only the two policy
files were renamed. We did not copy the simulator or agent code. Since
2026-12-04 it is installed from the same commit by
`ds340w/requirements-taubench.txt` and run (see `docs/decisions.md`, D14).
