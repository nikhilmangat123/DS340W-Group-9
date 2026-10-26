# Agentic datasets (parent papers 2 and 3)

The data from our first parent paper is described in `dataset-summary.md`. This
file covers the two datasets added under `third_party/`. Counts were taken from
the files with `ds340w/dataset_stats.py`; `ds340w/tests/test_agentic_data.py`
pins them.

## τ-bench saved trajectories (`third_party/tau-bench/`)

From Yao et al., ICLR 2025. In each run an AI agent acts as a customer-service
rep for a fictional store or airline, talks to a simulated customer (a language
model given private instructions) and reads or writes a database through API
tools, under a written policy.

| File | Agent model | Domain | Runs | Tasks | Trials per task | Pass rate | Tasks with both outcomes |
|---|---|---|---|---|---|---|---|
| `gpt-4o-retail.json` | GPT-4o | retail | 460 | 115 | 4 | 0.604 | 49 |
| `gpt-4o-airline.json` | GPT-4o | airline | 200 | 50 | 4 | 0.420 | 26 |
| `sonnet-35-new-retail.json` | Claude 3.5 Sonnet | retail | 920 | 115 | 8 | 0.692 | 67 |
| `sonnet-35-new-airline.json` | Claude 3.5 Sonnet | airline | 400 | 50 | 8 | 0.460 | 32 |

Total: 1,980 runs; 174 task/model combinations have at least one pass and one
fail.

**Record structure.** Each run is a JSON object with `task_id`, `trial`,
`reward` (1.0 or 0.0), `traj` and `info`. `traj` is the message list: a
`system` message holding the policy, then `user` (the simulated customer),
`assistant` (agent text and/or `tool_calls`) and `tool` (tool results).
`info.task` holds the hidden customer `instruction`, the expected `actions`
and any required `outputs`; `info.reward_info` explains the score.

**Label meaning.** A run passes when the final database equals the annotated
goal state and the agent told the customer every required fact. The authors
call this necessary but not sufficient: a run can pass while skipping a
confirmation the policy requires. Some failures were later traced to broken
tasks and fixed in τ²-bench, so labels are noisy on both sides.

**Why the trials differ.** The agent ran at temperature 0 and the simulated
customer at temperature 1, so differences between trials of a task come mainly
from how the customer phrased things.

**Policies.** `policies/retail.md` and `policies/airline.md` are the domain
policies the agent saw; the judge in our design sees them too.

## Who&When failure logs (`third_party/who-and-when/`)

From Zhang et al., ICML 2025. Each log is a failed run of a multi-agent system
on a GAIA or AssistantBench question, annotated by three experts with the agent
and step that caused the failure.

| Split | System | Logs | Length (steps) |
|---|---|---|---|
| `Hand-Crafted/` | Magentic-One | 58 | 5 to 130, median 32.5 |
| `Algorithm-Generated/` | CaptainAgent (AG2) | 126 | 5 to 10, median 10 |

**Record structure.** `question`, `ground_truth`, `history` (list of turns),
`mistake_agent`, `mistake_step`, `mistake_reason`, plus `is_corrected`
(hand-crafted) or `is_correct` (generated) and `level`. Hand-crafted turns have
`role` and `content`, where the role names the agent (for example
"Orchestrator (thought)"); generated turns add `name`.

**Quirks worth knowing.**

- `mistake_step` is stored as a string and indexes `history` from 0 (the
  annotation guideline says "Index from 0"). Our loader converts it to an int.
- In 6 of 184 logs the agent speaking at `mistake_step` is not the labelled
  `mistake_agent` (55/58 and 123/126 agree).
- Every log is a failure, which is why this dataset can test localization but
  not detection.
- The authors' released scorer compares step numbers as substrings, so a true
  step 1 counts as correct for a predicted 12. Use exact match.
- Decisive errors cluster early: by fifth of the log, 59, 46, 29, 18 and 32
  logs, median relative position 0.33.
