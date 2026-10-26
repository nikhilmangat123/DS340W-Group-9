# Source: Who&When

- Paper: Shaokun Zhang, Ming Yin, Jieyu Zhang, Jiale Liu, Zhiguang Han, Jingyang
  Zhang, Beibin Li, Chi Wang, Huazheng Wang, Yiran Chen, Qingyun Wu. *Which Agent
  Causes Task Failures and When? On Automated Failure Attribution of LLM
  Multi-Agent Systems.* ICML 2025 (PMLR 267).
  https://proceedings.mlr.press/v267/zhang25cq.html
- Repository: https://github.com/ag2ai/Agents_Failure_Attribution
- Commit copied from: `f4d2b6da464a826580e59b3a0eae15ea2d642d7c` (2026-02-05)
- License: MIT, copyright (c) 2025 Ming Yin. See `LICENSE`.

## What was copied

| Here | Upstream path | Count |
|---|---|---|
| `Hand-Crafted/*.json` | `Who&When/Hand-Crafted/` | 58 Magentic-One failure logs |
| `Algorithm-Generated/*.json` | `Who&When/Algorithm-Generated/` | 126 CaptainAgent failure logs |

The folder was renamed from `Who&When` to `who-and-when` to avoid an `&` in
paths; every JSON file is byte-identical to upstream (see `SHA256SUMS`). We did
not copy the authors' attribution code or paper PDF.
