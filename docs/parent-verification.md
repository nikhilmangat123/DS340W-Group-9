# Verifying the parent implementation (τ-bench)

Parent: Yao, Shinn, Razavi, Narasimhan, *τ-bench: A Benchmark for
Tool-Agent-User Interaction in Real-World Domains*, ICLR 2025
(arXiv 2406.12045). Code: github.com/sierra-research/tau-bench at
`59a200c6d575d595120f1cb70fea53cef0632f6b` (2026-03-18), installed by
`ds340w/requirements-taubench.txt`. All numbers below were produced on
2026-12-04 with Python 3.12.12 and can be regenerated with
`python ds340w/verify_parent.py` (about 40 seconds on 14 cores, no API key).

## 1. pass^k leaderboard

`ds340w/reproduce_leaderboard.py` recomputes pass^k (k = 1..4) from the four
saved trajectory files with the parent's formula from
`tau_bench/run.py::display_metrics`: for a task with c successes in n trials,
C(c,k)/C(n,k), averaged over tasks. It also calls `display_metrics` itself on
the same rewards; the two agree to 1e-12 on all 16 values.

| model (file) | domain | trials | pass^1 | pass^2 | pass^3 | pass^4 |
|---|---|---|---|---|---|---|
| gpt-4o | airline | 4 | 0.420 / 0.420 | 0.273 / 0.273 | 0.220 / 0.220 | 0.200 / 0.200 |
| gpt-4o | retail | 4 | 0.604 / 0.604 | 0.491 / 0.491 | 0.430 / 0.430 | 0.383 / 0.383 |
| claude-3-5-sonnet-20241022 (`sonnet-35-new`) | airline | 8 | 0.460 / 0.460 | 0.326 / 0.326 | 0.263 / 0.263 | **0.225 / 0.224** |
| claude-3-5-sonnet-20241022 (`sonnet-35-new`) | retail | 8 | 0.692 / 0.692 | 0.576 / 0.576 | 0.509 / 0.509 | 0.462 / 0.462 |

Each cell is README-reported / recomputed. 15 of 16 match at three decimals.
The exception is Claude 3.5 Sonnet airline pass^4: the saved runs give
0.224286, which rounds to 0.224, while the README shows 0.225. It is not a
rounding convention: other values (for example 0.604348 shown as 0.604) rule
out rounding up. We report it as a mismatch and do not know its cause.

**Which source the saved runs match.** They match the README leaderboard, not
the paper. The paper (arXiv v1, 17 June 2024, Table 2) reports pass^1 only, for
gpt-4o function calling: 61.2 on retail and 35.2 on airline, against 0.604 and
0.420 here. It has no Claude 3.5 Sonnet row (that model was released later)
and gives pass^k for k > 1 only as a figure. The saved runs were committed to
the repository on 2024-11-22 (`7362a17`). arXiv lists only v1; we could not
read the OpenReview camera-ready (the site blocked automated access), so any
updated table there is unchecked.

## 2. Replaying the saved runs

`ds340w/replay_rewards.py` rebuilds each env with `user_strategy="human"` (no
model is called), sets `task_index`, `task`, `data` and `actions` directly
instead of calling `env.reset()`, and replays each assistant message the way
the parent's `ToolCallingAgent` does: the first tool call through
`env.step()`, otherwise a respond action. The conversation ends where the
parent's would, on a terminating tool or a customer reply containing
`###STOP###`, and the reward comes from the parent's `env.calculate_reward()`.

**Minor revision.** The parent's `message_to_action` calls `json.loads()` on
the tool arguments. The Claude 3.5 Sonnet files store the arguments as dicts,
so it raises `TypeError` on 1318 of the 1320 Sonnet runs (measured). Our `to_action()` re-encodes dict
arguments as JSON and then calls the parent function unchanged. The parent's
code is not edited.

**Speed.** The environment's database is read once and cached as JSON text;
each reset parses a fresh copy. We measured `copy.deepcopy` of the parsed
data at 3 to 5 times slower than re-reading the files (airline 49.9 ms vs
15.7 ms, retail 22.3 ms vs 6.0 ms) and parsing the cached text at 10.6 ms and
4.2 ms, so we cache text rather than a deep copy. Runs are split over
processes. The mismatch file is byte-identical to a serial run that used
`copy.deepcopy`.

### Results at the pinned commit (`59a200c`)

| file | runs | rewards reproduced | runs with identical tool outputs | tool outputs differing |
|---|---|---|---|---|
| gpt-4o-retail.json | 460 | 431 | 71 | 389 / 3274 |
| gpt-4o-airline.json | 200 | 200 | 80 | 120 / 1164 |
| sonnet-35-new-retail.json | 920 | 841 | 95 | 841 / 7086 |
| sonnet-35-new-airline.json | 400 | 392 | 57 | 366 / 2761 |
| **total** | **1980** | **1864** | **303** | **1716 / 14285** |

Every mismatch is listed in `results/verification/replay_mismatches.csv`
with the task, trial, saved and replayed reward, and the first differing tool
output.

### Cause: the benchmark changed after the runs were recorded

We checked the full git history of tau-bench (93 commits). The saved
trajectories were added in `7362a17` (2024-11-22). Three later commits change
what a replay produces:

| commit | date | change | effect on replay |
|---|---|---|---|
| `718ffa1` (merged in PR #15 and #16, 2024-12-10) | 2024-11-10 | `calculate_reward()` now checks the database state on every task. Before, a task with expected outputs was scored on the outputs alone. | 106 runs saved as passes now score 0 (27 gpt-4o retail, 72 Sonnet retail, 7 Sonnet airline) |
| `7dd6d0d` | 2024-12-12 | Retail test task 33 loses its expected output `1093.34`. | 8 runs change reward |
| `404f33e` | 2025-01-16 | "Remove all references to province": every user address in both `users.json` files renames `province` to `state`; one ground-truth action (retail task 34) follows. | All 1677 runs whose tool outputs differ first differ on this field (the other 8 of the 1685 listed runs differ only in reward). It changes one reward: Sonnet retail task 111 trial 2 (saved 0, replayed 1), where the ground truth rewrites the user's address and the agent did not. With `province` in the data that rewrite changed the database; with `state` it is a no-op. |

That accounts for 115 of the 116 reward differences. The remaining one is a
recording artifact described below.

**Confirmation.** The same replay against tau-bench checked out at `7362a17`
(the commit that added the trajectories) reproduces **1979 of 1980** rewards,
and 14279 of 14285 tool outputs are byte-identical:

```bash
git clone https://github.com/sierra-research/tau-bench /tmp/tau-bench-7362a17
git -C /tmp/tau-bench-7362a17 checkout 7362a17
python ds340w/replay_rewards.py --tau-bench-src /tmp/tau-bench-7362a17 --out-dir results/verification/at-7362a17
```

| file | rewards reproduced at `7362a17` | tool outputs differing |
|---|---|---|
| gpt-4o-retail.json | 460 / 460 | 0 / 3274 |
| gpt-4o-airline.json | 200 / 200 | 0 / 1164 |
| sonnet-35-new-retail.json | 920 / 920 | 0 / 7086 |
| sonnet-35-new-airline.json | 399 / 400 | 6 / 2761 |

### The one run no replay can reproduce

Sonnet airline task 11, trial 1 (saved reward 0; replays give 1), and task 8,
trial 1 (reward matches, three tool outputs differ). In both, the agent booked
reservation HATHAT and later cancelled it. `book_reservation` stores the
caller's `payment_methods` list as the reservation's `payment_history`
without copying it, and `cancel_reservation` appends the refunds to that list.
In the Sonnet files the tool arguments are the same dict objects that were
saved, so the refunds (for example `+375` then `-375` on one certificate) were
written back into the saved `book_reservation` call after it ran. Replaying
the saved arguments therefore books with a total of 0 and gets "payment amount
does not add up". The GPT-4o files store arguments as JSON strings and are not
affected.

### Earlier test run

A test run before this one reported 199 of 200 for GPT-4o airline. This
version reproduces 200 of 200 at the pinned commit. We did not keep the test
code, so we cannot say which run differed.

## 3. Live run and the parent's LLM judge

Both need `OPENAI_API_KEY`, print an estimated cost and call count before any
call, and stop there without a key. As of 2026-12-04 neither has been run
with a key, so there are no results for them yet.

- `ds340w/run_parent_live.py` calls `tau_bench.run.run` with the tool-calling
  agent, gpt-4o-mini as agent and simulated customer, airline tasks 0-9, one
  trial. Estimate: about 231 calls and $0.16 (from GPT-4o's saved
  conversations on the same tasks, priced with litellm's table). `--full`
  (all 50 tasks, about $0.61) compares pass^1 with the leaderboard's
  gpt-4o-mini airline value of 0.225, whose customer model and trial count the
  README does not state. A dry run with litellm's `mock_response` (no network)
  went through the parent's loop, the results file and our report.
- `ds340w/run_parent_judge.py` runs `fault_assignment_analysis` and
  `fault_type_analysis` from `auto_error_identification.py`, unchanged, on the
  first 10 failed GPT-4o retail runs. Default judge model: gpt-4o-mini, the
  same model as the live check. gpt-4.1-nano would cost less, but OpenAI shut
  it down on 2026-10-23; gpt-5-nano costs less too but rejects the temperature
  the parent always sends. gpt-4o-mini is served until 2027-01-14, so the
  default has to change again before then. Estimate: at most 40 calls, about
  $0.02. With a stub client in place of the model the whole path runs offline
  (a test does this).

Things we noticed in the parent's judge, which we keep as they are:

- For tasks with expected outputs, `display_context` builds the prompt
  without the trajectory, so the judge never sees the conversation it is
  asked about.
- `display_traj` prints only each message's `content`, so GPT-4o's tool calls
  appear as "Assistant: None".
- The fault-type options say "The user called the wrong tool" where the agent
  is meant.
- On an error the parent's API writes a report to `~/.llm-primitives/log/`,
  outside the repository.

## 4. What this does and does not show

It shows that the parent's metric code, environment, tools and reward
function, installed from the pinned commit, reproduce the published
leaderboard from the authors' saved runs (15 of 16 values) and re-score those
runs consistently with the code that produced them. It does not re-run the
agents: that needs an API key and is a separate, small check
(`ds340w/run_parent_live.py`), not a reproduction of the leaderboard.
