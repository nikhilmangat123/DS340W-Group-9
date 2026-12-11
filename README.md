# DS 340W Group 9: Does Polish Fool the Judge?

**Project repository of Group 9 in DS 340W (Applied Data Sciences, Penn State,
Fall 2026).** It is not the official repository of any paper.

## Question

Can an LLM judge tell that an AI agent's multi-step workflow failed, or does
polished agent wording lead it to approve failed runs? We take τ-bench runs
where the same task passed in one trial and failed in another, rewrite only
the agent's own messages (plain, paraphrased, polished) while every tool call
and result stays byte-identical, and measure how often a judge approves the
failures. The design is in [docs/project-design.md](docs/project-design.md).

## Parent papers

| Role | Paper | What we use |
|---|---|---|
| **Implementation** | Yao, Shinn, Razavi, Narasimhan. *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.* ICLR 2025. [OpenReview](https://openreview.net/forum?id=roNSXZpUDN), [code](https://github.com/sierra-research/tau-bench) | Its code, installed at commit `59a200c` and verified below; its saved runs and policies in `third_party/tau-bench/`; its fault judge in `third_party/tau-bench-judge/`. |
| **Hypothesis** | Huang, Bu, Zhou, Qu, Liu, Yang, Xu, Zhao. *An Empirical Study of LLM-as-a-Judge for LLM Evaluation: Fine-tuned Judge Model is not a General Substitute for GPT-4.* Findings of ACL 2025, pp. 5880-5895. [ACL Anthology](https://aclanthology.org/2025.findings-acl.306/), [code](https://github.com/HuihuiChyan/UnlimitedJudge) | The finding that judges can prefer a better-written wrong answer. Cited only; this repository used to mirror its code (see [D13](docs/decisions.md)). |
| **Gap** | Zhang et al. *Which Agent Causes Task Failures and When? On Automated Failure Attribution of LLM Multi-Agent Systems.* ICML 2025. [PMLR](https://proceedings.mlr.press/v267/zhang25cq.html) | Its judges are told every run failed and asked where; nobody tested whether a judge detects the failure. Logs in `third_party/who-and-when/`. |

## Quick start

Python 3.11 or newer, CPU only, no API key. With [uv](https://docs.astral.sh/uv/)
(which is how we set it up; `python3.12 -m venv .venv` also works where that
interpreter has a working `venv`):

```bash
git clone https://github.com/nikhilmangat123/DS340W-Group-9.git && cd DS340W-Group-9
uv venv --seed --python 3.12 .venv
source .venv/bin/activate
pip install -r ds340w/requirements.txt -r ds340w/requirements-taubench.txt
python ds340w/verify_setup.py
```

## Verifying the parent implementation

The commands in the order we run them on camera. Times are from a fresh clone
on a 14-core Apple-silicon Mac.

| # | Command | What it shows | Time |
|---|---|---|---|
| 1 | `pip install -r ds340w/requirements.txt -r ds340w/requirements-taubench.txt` | tau-bench installs from GitHub at commit `59a200c` | 15-35 s |
| 2 | `python ds340w/verify_setup.py` | data checksums, `tau_bench` imports, both environments load with no model | ~5 s |
| 3 | `python ds340w/verify_parent.py` | the main check: pass^k leaderboard recomputed, then all 1980 saved runs replayed through the parent's environment and re-scored | ~40 s |
| 4 | `python -m pytest ds340w/tests` | 18 tests, no API key | ~3 s |
| 5 | `python ds340w/run_pipeline.py --config configs/parent_baseline.yaml` | the modular pipeline with the parent's blocks: pass^k and the database check | ~1 s |
| 6 | `python ds340w/run_parent_live.py` | the parent's own run loop on airline tasks 0-9 with gpt-4o-mini; prints the cost estimate first, skips without `OPENAI_API_KEY` | ~2 s without a key |
| 7 | `python ds340w/run_parent_judge.py` | the parent's LLM fault judge on 10 failed runs; prints the cost estimate first, skips without `OPENAI_API_KEY` | ~2 s without a key |

`verify_parent.py` exits with status 1 because two checks do not match
exactly. That is the honest result, explained below and in
[docs/parent-verification.md](docs/parent-verification.md).

### Results

**pass^k.** Recomputed from the saved runs with the parent's formula
(`tau_bench/run.py`, `display_metrics`), which we also call directly; both
agree on all 16 values. 15 of 16 match the tau-bench README leaderboard at
three decimals. The exception is Claude 3.5 Sonnet airline pass^4: the saved
runs give 0.224286, the README shows 0.225. The saved runs match the README,
not the paper: the paper's Table 2 (arXiv v1) reports gpt-4o pass^1 of 0.612
retail and 0.352 airline, against 0.604 and 0.420 in the saved runs, and has
no Claude 3.5 Sonnet row.

**Replay.** Each saved run is replayed through the parent's environment
(`user_strategy="human"`, so no model is called), every tool output is
compared with the saved one, and the reward is recomputed with
`env.calculate_reward()`.

| file | rewards reproduced at `59a200c` | at `7362a17` (when the runs were added) |
|---|---|---|
| gpt-4o retail | 431 / 460 | 460 / 460 |
| gpt-4o airline | 200 / 200 | 200 / 200 |
| Claude 3.5 Sonnet retail | 841 / 920 | 920 / 920 |
| Claude 3.5 Sonnet airline | 392 / 400 | 399 / 400 |
| **total** | **1864 / 1980** | **1979 / 1980** |

**Why 116 rewards differ at the pinned commit.** The benchmark changed after
the runs were recorded on 2024-11-22. In the tau-bench git history:

- `718ffa1` (merged 2024-12-10) makes the reward also check the database on
  tasks that have expected outputs; before, those tasks were scored on the
  outputs alone. 106 saved passes now score 0.
- `7dd6d0d` (2024-12-12) removes retail task 33's expected output. 8 runs
  change.
- `404f33e` (2025-01-16) renames `province` to `state` in every user address.
  Every one of the 1677 runs whose tool outputs differ first differs on this
  field, and it flips one reward.

Replayed against tau-bench at `7362a17`, the commit that added the runs,
1979 of 1980 rewards match and 14279 of 14285 tool outputs are identical. The
one left over is a recording artifact: in a Claude 3.5 Sonnet airline run the
saved `book_reservation` arguments were changed in place by a later
`cancel_reservation`, so they are not what the agent sent.

**Our one change to the parent's code path.** The parent's
`message_to_action` calls `json.loads()` on tool arguments, but the Claude 3.5
Sonnet files store them as dicts, so it raises `TypeError` on 1318 of the 1320
Sonnet runs. `ds340w/replay_rewards.py` re-encodes them as JSON before calling
the parent's function. No parent file is edited.

To repeat the history check:

```bash
git clone https://github.com/sierra-research/tau-bench /tmp/tau-bench-7362a17
git -C /tmp/tau-bench-7362a17 checkout 7362a17
python ds340w/replay_rewards.py --tau-bench-src /tmp/tau-bench-7362a17 --out-dir results/verification/at-7362a17
```

## Running the experiment

The main experiment of [docs/project-design.md](docs/project-design.md):
every kept matched pair is shown to two judges at four narration levels
(original, paraphrase, plain, polished) that differ only in the agent's own
words. Needs `OPENAI_API_KEY` for the judges (gpt-4o-2024-08-06 and
gpt-4o-mini-2024-07-18) and the `claude` command line logged in to a Claude
subscription for the rewriter (see [docs/decisions.md](docs/decisions.md),
D16 to D20). Every model call is cached under `results/cache/`, so a second
run costs nothing and a stopped run resumes where it left off.

Commands in video order:

| # | Command | What it shows |
|---|---|---|
| 1 | `python -m pytest ds340w/tests` | all tests, no API calls: span extraction, the invariance checks, verdict parsing, metrics, the pipeline with fakes |
| 2 | `python ds340w/run_experiment.py --stage data` | 145 of 174 pairs kept (13 replay mismatches, 16 tasks fixed later), `results/experiment/pairs.csv` and the label audit sheet |
| 3 | `python ds340w/run_experiment.py --stage pilot --yes` | 20 pairs, four levels, gpt-4o-mini; rewrite pass rates, FAR and TAR at the original level, the automatic gate (`results/experiment/pilot/gate.json`, `examples.md`) |
| 4 | `python ds340w/run_experiment.py --stage full --yes` | every kept pair, four levels, both judges, plus the answer-only judge |
| 5 | `python ds340w/run_experiment.py --stage analysis` | tables, tests, regression and figures in `results/experiment/full/` |
| 6 | `python ds340w/report_experiment.py` | the main table, the deltas (H1, H2), McNemar tests and the regression interaction |

`python ds340w/run_experiment.py --yes` runs steps 2 to 5 in one go and stops
at the pilot gate if it fails. OpenAI spend is added up in
`results/experiment/spend.json` and capped at $40.

## Study 2: what limits failure detection

Study 1 found no polish effect, but both judges were close to chance. Study 2
([docs/study2-plan.md](docs/study2-plan.md), preregistered before any call)
asks why, on the same 283 runs at the original level: does a judge do better
when the agent's own messages are hidden (narration-blind), or when it must
check each customer request against the tool calls before answering
(check-then-judge)? It also checks that Study 1's polished narration really
reads as more confident and fluent than plain. Outputs go to
`results/experiment/study2/`; OpenAI spend is capped at $15.

Commands in video order:

| # | Command | What it shows |
|---|---|---|
| 1 | `python -m pytest ds340w/tests` | all tests, no API calls, including the blind rendering (no agent text leaks, tool traffic unchanged), the check-then-judge parser, the failure classifier and the lexical counter |
| 2 | `python ds340w/run_study2.py --stage judges --smoke 5 --yes` | format check: both new judges on 5 pairs; the answers are reused by the full run |
| 3 | `python ds340w/run_study2.py --stage judges --yes` | narration-blind and check-then-judge, gpt-4o and gpt-4o-mini, 283 runs each (1,132 calls) |
| 4 | `python ds340w/run_study2.py --stage failure_types` | each run's write actions against the task's expected writes (a heuristic), `failure_types.csv` |
| 5 | `python ds340w/run_study2.py --stage rating` | manipulation check: marker counts per 100 words and a blind A/B rating of plain vs polished by claude-haiku-5-5 (`claude -p`, subscription) |
| 5b | `python ds340w/run_study2.py --stage cue --yes` | exploratory control, not preregistered (plan addendum): the full-transcript judge with only the blind prompt's "decide from what the customer asked and what the tools did" sentence added |
| 6 | `python ds340w/run_study2.py --stage analysis` | comparison table, paired differences, McNemar tests, failure-type table, figure |
| 7 | `python ds340w/report_experiment.py --study2` | everything above printed for the recording |

`python ds340w/run_study2.py --yes` runs steps 3 to 6 in one go. Every model
call is cached, so a rerun costs nothing.

## Study 3: a small trained detector

Can a small model trained on other tasks spot failed runs better than the
LLM judges? ([docs/study3-plan.md](docs/study3-plan.md), preregistered
before training.) Every one of the 1,980 saved runs is scored out of fold
(5-fold GroupKFold by task, so no run is scored by a model that saw its
task), from the full transcript, the agent's narration only, or the
structure only. Model A is TF-IDF + logistic regression, model B
sentence-transformers/all-MiniLM-L6-v2 embeddings + logistic regression, both
on CPU. No API call is made. Outputs go to `reports/study3/`.

Commands in video order:

| # | Command | What it shows |
|---|---|---|
| 1 | `python -m pytest ds340w/tests/test_study3.py` | the group split, the three feature views, the threshold set on training data only, the leakage check |
| 2 | `python ds340w/detector.py --models tfidf embed` | the leakage check on all 1,980 runs, then out-of-fold scores for both models and all three views (model B downloads the MiniLM model once) |
| 3 | `python ds340w/study3.py` | comparison table next to the Study 1 and 2 judges, paired tests (H7, H8), top n-grams, failure types, figure |
| 4 | `python ds340w/report_experiment.py --study3` | everything above printed for the recording |

## Repository layout

| Where | What |
|---|---|
| `ds340w/` | Our code: verification scripts, loaders, the pipeline. Start with [ds340w/README.md](ds340w/README.md). |
| `ds340w/pipeline/` | Swappable blocks (sources, transforms, judges, metrics) and the cached LLM client. |
| `configs/` | Pipeline configs. |
| `docs/` | [Project design](docs/project-design.md), [parent verification](docs/parent-verification.md), [parent papers](docs/parent-papers.md), [datasets](docs/agentic-datasets.md), [decision log](docs/decisions.md). |
| `third_party/` | τ-bench saved runs and policies, the τ-bench fault judge script, Who&When logs; unchanged, with licenses and checksums. |
| `results/` | Outputs of the scripts (not committed). |

Attribution and licenses are in [NOTICE.md](NOTICE.md).
