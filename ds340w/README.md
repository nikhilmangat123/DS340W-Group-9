# `ds340w/`: Group 9 project code

Everything in this directory is written by DS 340W Group 9. It loads the
τ-bench and Who&When data in `../third_party/`.

## Setup (CPU only, no API key)

From the repository root, with Python 3.11 or newer:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r ds340w/requirements.txt
```

## Verify the setup

```bash
python ds340w/verify_setup.py
```

This checks the τ-bench and Who&When files against their checksums and
expected counts. It exits non-zero if anything fails and prints no stack
traces on the happy path.

Tests:

```bash
python -m pytest ds340w/tests
python ds340w/tests/test_agentic_data.py     # same tests without pytest
```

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
