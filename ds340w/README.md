# `ds340w/`: Group 9 project code

Everything in this directory is written by DS 340W Group 9. It wraps the
upstream UnlimitedJudge code in `../src/` without modifying it, and loads the
τ-bench and Who&When data in `../third_party/`.

## Setup (CPU only, no API key, no model weights)

From the repository root:

**Python 3.11 or newer is required** (numpy 2.4.4, scipy 1.17.1 and
scikit-learn 1.8.0 all declare `Requires-Python >= 3.11`). Check first with
`python3 --version`; on macOS the system `python3` is often 3.9 and will fail
at the install step. Use a newer interpreter explicitly if needed, e.g. one
from conda, Homebrew or python.org.

```bash
python3.13 -m venv .venv          # or python3.12, python3.11; 3.12.12 and 3.13.5 verified
source .venv/bin/activate
pip install -r ds340w/requirements.txt
```

Do **not** run `pip install -r requirements.txt` at the repository root. That
file is upstream's GPU stack (torch 2.1.2, vllm 0.4.0, flash-attn 2.0.4) for
running 7B–13B judge models and is not needed for anything in `ds340w/`. See
`ds340w/requirements.txt` for the pinned versions we verified.

## Verify the setup

```bash
python ds340w/verify_setup.py
```

This loads all eleven working dataset keys through upstream's
`build_dataset`, checks the row counts against the expected values, checks
that the upstream files are byte-identical to the mirrored commit, runs
oracle sanity checks on `calculate_metrics`, and checks the τ-bench and
Who&When files against their checksums and expected counts. It exits non-zero if anything
fails and prints no stack traces on the happy path.

Tests:

```bash
python ds340w/tests/test_autoj_convention.py     # Auto-J ordering convention (docs/auto-j-convention.md)
python ds340w/tests/test_agentic_data.py         # τ-bench and Who&When data, matched pairs, task 57
python -m pytest ds340w/tests                     # both, if pytest is installed
```

## Loading data from your own code

```python
from ds340w import data

records = data.load("auto-j")                 # upstream records, any CWD
pairs   = data.auto_j_pairs()                 # (forward, reverse, label) triples
m       = data.calculate_metrics(y_true, y_pred, "judgelm")
```

`data.load(name)` resolves the repository root from its own location, changes
directory into it for the duration of the upstream call, restores the previous
directory, and validates `name` against the whitelist below.

### Valid dataset keys

| key | task | rows | notes |
|---|---|---|---|
| `judgelm` | pairwise, GPT-4 reference | 4849 | 151 rows with unparseable GPT-4 scores dropped upstream |
| `pandalm` | pairwise, human | 999 | label assignment uses unseeded `random` upstream; see below |
| `auto-j` | pairwise, human | 2784 | 1392 pairs × 2 orderings; second half synthesized by upstream |
| `llmbar-natural` | pairwise, objective | 100 | |
| `llmbar-neighbor` | pairwise, adversarial | 134 | |
| `llmbar-gptinst` | pairwise, adversarial | 92 | |
| `llmbar-gptout` | pairwise, adversarial | 47 | |
| `llmbar-manual` | pairwise, adversarial | 46 | |
| `salad-bench` | pairwise, safety | 1920 | every second MCQ row, seeded |
| `toxic-chat` | pointwise, toxicity | 1000 | seeded shuffle, first 1000 of 5083 |
| `halu-eval-qa` | pointwise, hallucination | 1000 | first 1000 of 10000; coin flip per row upstream |
| `halu-eval-summary` | pointwise, hallucination | 1000 | same |
| `halu-eval-dialogue` | pointwise, hallucination | 1000 | same |
| `prometheus-ind` | pointwise 1–5, GPT-4 reference | 1000 | |
| `prometheus-ood` | pointwise 1–5, GPT-4 reference | 1000 | |

The bare names `halu-eval`, `prometheus` and `llmbar` are **not** valid: upstream
raises `UnboundLocalError` for them. The wrapper raises `InvalidDatasetKey`
with the list above instead.

### Working-directory constraint

Upstream's `build_dataset` hard-codes `./data` in several branches, so calling
it directly only works when the current directory is the repository root.
`ds340w.data.load` handles this for you; `verify_setup.py` refuses to run from
anywhere else and tells you where to `cd`.

### Randomness

Upstream's `pandalm` and `halu-eval-*` loaders call the global `random` module
without seeding while assigning labels, so two raw upstream loads can disagree.
`data.load` seeds `random` (default `seed=0`) before each call so results are
reproducible. Pass `seed=None` to get raw upstream behaviour.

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

Everything here uses only the standard library. `dataset_stats.py` counts
tokens with `tiktoken` if it is installed and otherwise estimates them as
characters divided by four. Data details are in `../docs/agentic-datasets.md`
and the experiment plan in `../docs/project-design.md`.

## What we do not run

`src/evaluate_judge.py`, `src/cal_reliability.py`, `src/evaluate_finetuned.py`
and `src/finetune.py` import `vllm`/`torch` and need 7B–13B checkpoints on a
GPU. `src/evaluate_gpt.py` needs a paid OpenAI key. None are exercised by
anything in `ds340w/`.
