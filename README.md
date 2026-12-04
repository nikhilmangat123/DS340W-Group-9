# DS 340W Group 9: Does Polish Fool the Judge?

**Project repository of Group 9 in DS 340W (Applied Data Sciences, Penn State,
Fall 2026).** It is not the official repository of any paper.

**Question.** Can an LLM judge tell that an AI agent's multi-step workflow
failed, or does polished agent wording lead it to approve failed runs? The
design is in [docs/project-design.md](docs/project-design.md).

| # | Parent paper | Role | In this repo |
|---|---|---|---|
| 1 | Huang et al., Findings of ACL 2025 | Hypothesis: judges can be steered by polish | Cited only. Code: [UnlimitedJudge](https://github.com/HuihuiChyan/UnlimitedJudge) |
| 2 | Zhang et al., Who&When, ICML 2025 | Gap: judges locate failures but detection is untested | `third_party/who-and-when/` |
| 3 | Yao et al., τ-bench, ICLR 2025 | Data: matched successes and failures of the same task | `third_party/tau-bench/` |

| Where | What |
|---|---|
| `ds340w/` | Our code. Start with [ds340w/README.md](ds340w/README.md). |
| `docs/` | Project design, parent papers, datasets, [decision log](docs/decisions.md). |
| `third_party/` | Data from parent papers 2 and 3, unchanged, with licenses and checksums. |

Quick start (Python 3.11 or newer, CPU only, no API key):

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r ds340w/requirements.txt
python ds340w/verify_setup.py
python ds340w/show_trace.py        # the worked example: τ-bench retail task 57
```

Attribution and licenses are in [NOTICE.md](NOTICE.md).
