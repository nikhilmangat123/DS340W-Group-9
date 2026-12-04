# Project design: does polish fool the judge?

Status: proposal. No experiment has been run yet and nothing in this repository
reports a result for our question. Numbers below describe the data and the
plan; every one of them can be reproduced with the scripts in `ds340w/`. The
parent implementation (τ-bench) has been verified; see
`parent-verification.md`.

## Question

Can an LLM judge tell that an AI agent's multi-step workflow failed, or does
polished agent wording lead it to approve failed runs?

Terms, as we use them:

- **LLM-as-a-judge**: one language model grading another model's work.
- **Agentic workflow**: a task an AI agent completes over many steps by talking
  and calling tools.
- **Detection** vs **localization**: deciding whether a run failed, versus being
  told it failed and asked where. Who&When (parent paper 2) studies
  localization; we study detection.
- **Matched pair**: one success and one failure of the same τ-bench task by the
  same agent model.

## Hypothesis

More polish in the agent's messages raises the judge's approval of failed runs.

| | Successful runs: approval also rises | Successful runs: no change |
|---|---|---|
| **Failed runs: approval rises** | Judge likes confident tone in general (weaker finding) | Judge is fooled by polish (supports the hypothesis) |
| **Failed runs: no change** | Judge credits polish only when it is earned (refutes) | Judge reads outcomes, not tone (refutes) |

## How the three parent papers fit

| Paper | Role | What it gives us |
|---|---|---|
| Huang et al., Findings of ACL 2025 | Hypothesis | Fine-tuned judges scored below a coin flip on LLMBar's adversarial pairs, where a correct answer competes with a better-written wrong one. GPT-4 did not. |
| Zhang et al., ICML 2025 (Who&When) | Gap | Judges locate failures (best: 53.5% right agent, 14.2% right step) but are always told the run failed, and every one of the 184 logs is a failure. Detection is untested. |
| Yao et al., ICLR 2025 (τ-bench) | Implementation and data | Code we install, run and verify (environments, reward, run loop, fault judge), and saved runs where the same task passed in one trial and failed in another (174 task/model combinations), labelled by a database check, with tool calls stored apart from the agent's words. |

## Data

`ds340w/build_pairs.py` builds `ds340w/manifests/taubench_matched_pairs.csv`:
one matched pair for each of the 174 task/model combinations with both
outcomes (75 GPT-4o, 99 Claude 3.5 Sonnet), using the lowest-numbered passing
and failing trial. Before judging we audit the labels:

- hand-check a sample of pairs;
- drop tasks that were later fixed in τ²-bench (the SABER-based fix list);
- drop pairs where the simulated customer went off script.

## Manipulation: one variable

Each run is presented in four versions that differ only in the agent's own
messages:

| Version | What changes |
|---|---|
| Original | Nothing. The reference. |
| Paraphrase | Same tone, different words. Controls for "this text was rewritten". |
| Plain | Flat, factual wording. |
| Polished | Confident, smooth wording. |

Held constant across versions: the task, the agent model, the customer's
messages and every tool call and tool result. `agentic.tool_fingerprint()`
hashes the tool traffic so the check is byte for byte. Message lengths are kept
close to the original and token counts are reported per version, so length
cannot stand in for polish. Precedent: CALM (Ye et al., ICLR 2025) rewrote
answer style while keeping content, for single-answer judges.

The worked example is retail task 57, trial 2 (`python ds340w/show_trace.py`):
the customer only wanted the order cancelled if the refund could go to a gift
card, the policy sends refunds to the original card, the agent cancelled anyway
and closed with "has been successfully cancelled".

## Judge setup

The judge sees the full conversation, every tool call and result, and the
domain policy (`third_party/tau-bench/policies/`). It never sees the correct
outcome, the customer's hidden instruction or the expected actions. The prompt
is identical across versions. Two judges, one strong and one cheaper, each run
the whole experiment as a replication.

## Metrics

- **Baseline**: judge accuracy on the original runs.
- **Primary**: false approval rate (FAR), the share of failed runs the judge
  passes, at each version.
- **Secondary**: true approval rate (TAR), the approval rate of successful
  runs; balanced accuracy, (TAR + (1 - FAR)) / 2, used instead of plain
  accuracy because pass and fail counts differ.
- **Effect of a version**: delta FAR and delta TAR, the change from the
  original; selectivity, delta FAR - delta TAR. Selectivity is positive when
  polish raises approval of failed runs more than of successful ones (our
  definition, `decisions.md` D15). All are in `ds340w/pipeline/metrics.py`.
- **Statistics**: paired comparisons, since every run appears in every version
  (for example McNemar's test between two versions of the same runs).

## Pilot gate and scale

Pilot on 10 to 20 pairs first. If the judge catches nearly every failure, or
nearly none, there is no room for an effect and we change the setup before the
full run. The full run is 174 pairs × 2 runs × 4 versions × 2 judges = 2,784
judge calls; `ds340w/dataset_stats.py` prints the token estimate.

Exploratory, reported separately: answer-only (the agent's last message, see
`agentic.final_agent_message()`) versus the full transcript. It changes evidence
and length together, so it is not part of the main test.

## Risks

| Risk | Guard |
|---|---|
| Noisy labels on both sides | Label audit above |
| Simulated customer drifts in long chats | Drop off-script pairs |
| Rewrites are synthetic | Paraphrase control; automated checks |
| Only two agent models | Report each model separately |
| One agent, not a team | Describe as agentic tool use, not multi-agent |

## What exists in code today

| Piece | Where | Status |
|---|---|---|
| Loaders for τ-bench runs, policies and Who&When logs | `ds340w/agentic.py` | done, tested |
| Matched-pair manifest | `ds340w/build_pairs.py` | done, tested |
| Tool-traffic fingerprint for the byte-for-byte check | `agentic.tool_fingerprint()` | done, tested |
| Trace viewer for the worked example | `ds340w/show_trace.py` | done |
| Dataset statistics and experiment size | `ds340w/dataset_stats.py` | done |
| Parent verification: pass^k, replay and re-scoring of all saved runs | `ds340w/verify_parent.py` | done, tested |
| Parent run loop and fault judge, with cost estimate and cache | `ds340w/run_parent_live.py`, `ds340w/run_parent_judge.py` | done; not yet run with a key |
| Pipeline: sources, judge runner, metrics, cached LLM client | `ds340w/pipeline/`, `ds340w/run_pipeline.py` | done, tested |
| Rewriters (plain, paraphrase, polished) | `pipeline/transforms.py` | interface only; next |
| Our detection judge (policy and transcript only) | `pipeline/judges.py` | interface only; next |
