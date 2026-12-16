# Polish-controlled narration for τ-bench agent runs

A small dataset from our DS 340W project (Group 9, Penn State, Fall 2026):
283 τ-bench customer-service agent runs (141 successful, 142 failed), each
with the agent's own messages at four wording levels, **original**,
**paraphrase**, **plain** and **polished**, while every customer message,
tool call and tool result stays byte-identical. It was built to test whether
LLM judges approve failed runs more often when the agent's wording is more
polished (they did not; see [reports/](../reports/README.md)).

## Files

| file | rows | what |
|---|---|---|
| `narration_rewrites.jsonl` | 1,132 | one line per run and level (283 runs x 4 levels), the narration spans |
| `pairs.csv` | 145 | the matched pairs used: same task and agent model, one passing and one failing run |
| `dropped_pairs.csv` | 29 | matched pairs left out, with the reason |

Total size is about 3.9 MB. Regenerate with `python ds340w/export_dataset.py`
(needs the untracked rewrite cache in `results/`); `python -m pytest
ds340w/tests/test_export_dataset.py` checks the files.

## How it was built

1. **Runs.** τ-bench (Yao et al., ICLR 2025) saved the trajectories of a
   GPT-4o agent and a Claude 3.5 Sonnet agent on its retail and airline
   tasks, several trials each, scored by a database check (reward 1 = the
   final database matches the expected one).
2. **Matched pairs.** For every task and agent model with at least one
   passing and one failing trial we take the lowest-numbered of each: 174
   pairs. We drop 13 whose saved reward differs from the reward we get by
   replaying the run through the parent's environment, and 16 whose task was
   fixed later in τ²-bench or the SABER fix list: 145 pairs, 290 runs
   (`docs/decisions.md`, D17; `ds340w/experiment_data.py`).
3. **Narration spans.** A span is the text of an agent message outside any
   embedded tool markup (`ds340w/pipeline/spans.py`, D18). Customer messages,
   tool calls and tool results are never spans.
4. **Rewrites.** claude-sonnet-5-5 (through the `claude` command line)
   rewrote all spans of a run in one call per level with prompt
   `ds340w/prompts/rewrite_v2.md`. Each rewrite had to pass four automatic
   checks: structure byte-identical, facts (numbers, ids, product and airport
   names) preserved, claims preserved (checked by claude-haiku-5-5), and
   length within 10% overall and 25% per span. A failed rewrite was retried
   with the problems fed back, up to four attempts in all; a run that failed
   any level was dropped from every level. 7 of the 290 runs were dropped
   this way (4 successful, 3 failed), leaving 283.

The rewriting and its checks are section 3.5 of our project paper; every
choice is written down in
[docs/project-design.md](../docs/project-design.md) and
[docs/decisions.md](../docs/decisions.md), D16 to D22. The level definitions
are Table 1 of the paper, repeated in the rewrite prompt.

## Fields

### narration_rewrites.jsonl

| field | type | meaning |
|---|---|---|
| `item_id` | string | run id, `agent_model/domain/task_id/trial` |
| `pair_id` | string | matched pair, `agent_model/domain/task_id` |
| `agent_model` | string | `gpt-4o` or `claude-3.5-sonnet` (the agent that produced the run) |
| `domain` | string | `retail` or `airline` |
| `task_id` | int | τ-bench test task index |
| `trial` | int | trial number in the saved results |
| `outcome` | string | `pass` or `fail`, from the saved reward |
| `reward` | float | the saved τ-bench reward (1.0 or 0.0) |
| `level` | string | `original`, `paraphrase`, `plain` or `polished` |
| `rewriter_model` | string or null | `claude-sonnet-5-5`; null at the original level |
| `prompt_version` | string or null | `rewrite_v2`; null at the original level |
| `attempts` | int | attempts the accepted rewrite took (1 to 4); 0 at the original level |
| `n_spans` | int | number of spans, the same at every level of a run |
| `span_locations` | list of [int, int] | for each span, the message index in the trajectory and the text piece inside that message |
| `spans` | list of strings | the narration, in order |

### pairs.csv

`pair_id`, `agent_model`, `domain`, `task_id`, `pass_trial`, `fail_trial`;
`pilot` (one of the 20 pilot pairs, seed 0); `pass_run_in_dataset` and
`fail_run_in_dataset` (false for the 7 runs dropped after a failed rewrite).

### dropped_pairs.csv

The same pair fields, plus `reason` (`replayed reward differs`: 13; `task
fixed later`: 16) and `detail` (the mismatching run, or the source of the
fix).

## Counts

| | runs | spans per level | words, original | words, plain | words, polished |
|---|---|---|---|---|---|
| all | 283 | 2,603 | 145,795 | 137,034 | 148,077 |

| agent model | domain | successful | failed |
|---|---|---|---|
| Claude 3.5 Sonnet | retail | 54 | 54 |
| Claude 3.5 Sonnet | airline | 26 | 27 |
| GPT-4o | retail | 41 | 42 |
| GPT-4o | airline | 20 | 19 |

Mean attempts per accepted rewrite: paraphrase 1.08, plain 1.35, polished
1.45.

## Rejoining the spans to the full trajectories

The spans replace only the agent's text, so you need the original runs. They
are in `third_party/tau-bench/historical_trajectories/` (or the source below).

```python
import json
from ds340w import agentic
from ds340w.pipeline import spans

row = json.loads(open("data/narration_rewrites.jsonl").readline())
run = agentic.get_tau_run(row["agent_model"], row["domain"], row["task_id"], row["trial"])
traj = spans.apply_spans(run["traj"], row["spans"])   # the run at row["level"]
assert agentic.tool_fingerprint(traj) == agentic.tool_fingerprint(run["traj"])
```

`apply_spans` puts the i-th span back at `span_locations[i]`, keeping the
whitespace and any embedded tool markup around it. Without this repository:
for each location `[m, p]`, split the content of message `m` into text and
markup pieces (markup is a `function_calls` or `think` block, with or
without an `antml:` prefix) and replace text piece `p`, trimmed, with the
span.

## What is not here

No judge verdicts, claims-checker outputs, model caches or keys. The judge
verdicts for these runs are in
[reports/study1/verdicts.csv](../reports/study1/verdicts.csv) (four levels x
three judges) and [reports/study2/](../reports/study2/) (original level,
judge variants), joined on `item_id` and `version` (= `level`).

## Source, license and attribution

- **Source runs:** τ-bench saved trajectories, Sierra, at commit
  `59a200c6d575d595120f1cb70fea53cef0632f6b`:
  https://github.com/sierra-research/tau-bench/tree/59a200c6d575d595120f1cb70fea53cef0632f6b/historical_trajectories
  Yao, Shinn, Razavi, Narasimhan. *τ-bench: A Benchmark for Tool-Agent-User
  Interaction in Real-World Domains.* ICLR 2025.
- **License:** the original spans and run metadata come from τ-bench, MIT
  License, Copyright (c) 2024 Sierra (full text in
  `third_party/tau-bench/LICENSE`, which must accompany copies of that
  material). The pair selection and the rewrites are ours, released under
  the MIT License in [LICENSE](../LICENSE), Copyright (c) 2026 DS 340W
  Group 9.
- **Cite:** see "How to cite" in the [main README](../README.md).
