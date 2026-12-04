# Third-party data

Data and one script from our parent papers, copied unchanged from the
authors' public repositories. Both sources are MIT licensed; each folder keeps
its upstream `LICENSE`, a `SOURCE.md` saying exactly what was copied and from
which commit, and a `SHA256SUMS` file. `python ds340w/verify_setup.py` checks
the checksums, so any accidental edit shows up as a failure.

| Folder | Paper | What it holds |
|---|---|---|
| `tau-bench/` | Yao et al., τ-bench, ICLR 2025 | Saved agent trajectories (GPT-4o and Claude 3.5 Sonnet, retail and airline) and the two domain policies |
| `tau-bench-judge/` | Yao et al., τ-bench, ICLR 2025 | `auto_error_identification.py`, the parent's LLM fault judge, which `pip install` does not include |
| `who-and-when/` | Zhang et al., Who&When, ICML 2025 | 184 annotated multi-agent failure logs |
