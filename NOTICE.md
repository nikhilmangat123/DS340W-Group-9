# NOTICE

This repository is the DS 340W (Applied Data Sciences, Penn State) course
project of Group 9, on whether LLM judges can tell when an AI agent's workflow
failed. Everything under `ds340w/` and `docs/` is written by Group 9. The
third-party material it contains is listed below; all rights in it remain with
its authors.

## Third-party files under `third_party/`

All sources are MIT licensed. The license files are kept next to the files,
and every file is unchanged from the source commit listed in that folder's
`SOURCE.md` (checked by `SHA256SUMS`).

| Directory | Source | License | Contents |
|---|---|---|---|
| `third_party/tau-bench/` | Yao et al., τ-bench, ICLR 2025. github.com/sierra-research/tau-bench at `59a200c` | MIT, (c) 2024 Sierra | Saved agent trajectories (GPT-4o and Claude 3.5 Sonnet, retail and airline) and the two domain policies |
| `third_party/tau-bench-judge/` | Same repository and commit | MIT, (c) 2024 Sierra | `auto_error_identification.py`, the parent's LLM fault judge |
| `third_party/who-and-when/` | Zhang et al., Who&When, ICML 2025. github.com/ag2ai/Agents_Failure_Attribution at `f4d2b6d` | MIT, (c) 2025 Ming Yin | 58 hand-crafted and 126 algorithm-generated failure logs |

## Installed, not redistributed

`ds340w/requirements-taubench.txt` installs the tau-bench package (MIT,
(c) 2024 Sierra) from GitHub at commit `59a200c` into your environment. Its
code is not copied into this repository apart from the file listed above.

## Earlier contents

Until December 2026 this repository was a full-history mirror of
UnlimitedJudge (https://github.com/HuihuiChyan/UnlimitedJudge), the code
release of Huang et al., *An Empirical Study of LLM-as-a-Judge for LLM
Evaluation: Fine-tuned Judge Model is not a General Substitute for GPT-4*,
Findings of ACL 2025 (https://aclanthology.org/2025.findings-acl.306/). Its
code and its eight evaluation sets were removed from the working tree because
the project no longer uses them (see `docs/decisions.md`, D13). The upstream
commits remain in the git history, which therefore still contains that code
and data. The upstream repository has no LICENSE file and states no
redistribution grant, so that code should not be described as open source. All
rights in it remain with its authors.

Please cite the original papers in any work that uses this repository.
