# `ds340w/`: Group 9 project code

Everything in this directory is written by DS 340W Group 9. It runs the
parent implementation (τ-bench, installed from GitHub) and loads the τ-bench
and Who&When data in `../third_party/`.

## Setup

From the repository root, with Python 3.11 or newer (3.12.12 verified):

```bash
uv venv --seed --python 3.12 .venv      # or: python3.12 -m venv .venv
source .venv/bin/activate
pip install -r ds340w/requirements.txt -r ds340w/requirements-taubench.txt
python ds340w/verify_setup.py
```

`requirements.txt` is what our own code needs: pytest, pyyaml, the analysis
libraries (numpy, scipy, pandas, statsmodels, matplotlib) and, for Study 3,
scikit-learn, sentence-transformers and torch (CPU).
`requirements-taubench.txt` installs tau-bench at commit `59a200c` and pins
its dependencies. Nothing here needs a GPU. Only `run_parent_live.py`,
`run_parent_judge.py` and LLM judges in the pipeline need `OPENAI_API_KEY`;
each prints its estimated cost and call count first and does nothing without
the key. Keep the key in your shell environment, never in a file in the repo
(`.env` is ignored by git all the same).

## Verifying the parent implementation

| Script | What it does | API key |
|---|---|---|
| `verify_setup.py` | Checksums of `third_party/`, run counts, `tau_bench` imports, retail and airline envs load with `user_strategy="human"` | no |
| `verify_parent.py` | Runs the next two in order with one summary. The main command. | no |
| `reproduce_leaderboard.py` | pass^k (k = 1..4) from the four saved files vs the README leaderboard and the paper; also calls the parent's `display_metrics` | no |
| `replay_rewards.py` | Replays every saved run through the parent env and re-scores it with `env.calculate_reward()`; `--tau-bench-src` replays against another checkout | no |
| `run_parent_live.py` | `tau_bench.run.run` with gpt-4o-mini on airline tasks 0-9 (`--full` for all 50) | yes |
| `run_parent_judge.py` | The parent's fault judge (`auto_error_identification.py`) on the first N failed saved runs | yes |

Outputs go to `../results/verification/`, `../results/live/` and
`../results/parent_judge/`. Results and the explanation of every mismatch are
in `../docs/parent-verification.md`.

## The pipeline (`ds340w/pipeline/`)

Each block is registered by name and picked from a config file, so the next
assignment can replace one block at a time.

| Kind | Registered names | Notes |
|---|---|---|
| source | `saved_runs`, `matched_pairs`, `live_runs`, `experiment_pairs` | built on `agentic.py`; each yields `Item` records with the ground-truth outcome. `experiment_pairs` applies the exclusions in `experiment_data.py` (`subset: pilot` or `all`). |
| transform | `identity`; `plain`, `paraphrase`, `polished` | `identity` is the parent setting. The rewriters (`pipeline/rewriter.py`) call `claude -p` once per trajectory and level, check structure, facts, length (`pipeline/invariance.py`) and claims, regenerate up to three times, and cache every result. Spans come from `pipeline/spans.py`. |
| judge | `database_check`, `fault_assignment`, `detection`, `detection_blind`, `detection_check`, `detection_cue` | `database_check` is the parent's reward (saved, or recomputed by replay). `fault_assignment` is the parent's LLM judge, unchanged. `detection` is our judge (`view: full` or `final_message`): policy and rendered transcript (`pipeline/render.py`) only, strict verdict parsing, one retry, then abstention. The Study 2 variants hide the agent's messages (`detection_blind`), list each request before answering (`detection_check`) or add one instruction to the Study 1 prompt (`detection_cue`, exploratory). |
| metric | `pass_hat_k`, `judge_rates`, `polish_effect` | pass^k; FAR, TAR, balanced accuracy; delta FAR, delta TAR, selectivity (definitions in `../docs/decisions.md`, D15 and D20). The full experiment analysis (bootstrap CIs, McNemar, GEE, figures) is `ds340w/analysis.py`. |

```bash
python ds340w/run_pipeline.py --config configs/parent_baseline.yaml      # no key needed
python ds340w/run_pipeline.py --config configs/parent_fault_judge.yaml   # LLM judge; skips without a key
```

A run writes `results/<run_name>/` with a copy of the config, `verdicts.csv`
and `metrics.csv`. Every model call goes through `pipeline/llm.py`, which
caches each response under `results/cache/llm/` keyed by the exact request,
so a rerun of the same config costs nothing. To add a block, subclass the
interface in the matching module and decorate it with
`@register("judge", "my_judge")`; it can then be named in a config.

## The three studies and the release

| Script | Study | What it does | API key |
|---|---|---|---|
| `run_experiment.py` | 1 | data selection, pilot and gate, rewrites, both judges, analysis (`experiment_data.py`, `analysis.py`) | yes, unless cached |
| `run_study2.py`, `study2.py` | 2 | narration-blind and check-then-judge judges, the cue control, analysis | yes, unless cached |
| `failure_types.py` | 2 | heuristic failure type of each run from its write actions | no |
| `manipulation.py` | 2 | manipulation check for Study 1: marker counts and a blind A/B rating (`claude -p`) | rating only |
| `detector.py`, `study3.py` | 3 | trained detectors (TF-IDF and MiniLM + logistic regression), out of fold by task, and the comparison with the judges | no |
| `report_experiment.py` | all | prints the saved tables (`--study2`, `--study3`) | no |
| `export_reports.py`, `export_dataset.py` | all | copy the evidence to `../reports/` and the dataset to `../data/` | no |

## Tests

```bash
python -m pytest ds340w/tests
python ds340w/tests/test_agentic_data.py       # also run without pytest
python ds340w/tests/test_parent_pipeline.py
```

No test calls a model. Tests that need `tau_bench` are skipped if it is not
installed.

## Agentic data (parent papers 2 and 3)

```bash
python ds340w/show_trace.py                 # τ-bench retail task 57, trial 2, turn by turn
python ds340w/build_pairs.py                # rebuild manifests/taubench_matched_pairs.csv
python ds340w/build_pairs.py --check        # confirm the saved manifest is current
python ds340w/dataset_stats.py              # counts, error positions, experiment size
```

```python
from ds340w import agentic

runs  = agentic.load_tau_runs("gpt-4o", "retail")      # saved τ-bench runs
pairs = agentic.matched_pairs()                         # 174 MatchedPair records
run   = agentic.get_tau_run("gpt-4o", "retail", 57, 2)
agentic.turns(run["traj"])                              # customer / agent / tool_call / tool_result
agentic.final_agent_message(run["traj"])                # our "answer-only" definition
agentic.tool_fingerprint(run["traj"])                   # hash of all tool traffic
logs  = agentic.load_whowhen("Hand-Crafted")            # Who&When failure logs
```

`agentic.py` uses only the standard library. Data details are in
`../docs/agentic-datasets.md` and the experiment plan in
`../docs/project-design.md`.
