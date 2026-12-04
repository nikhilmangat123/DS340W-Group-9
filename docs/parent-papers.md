# Parent papers

Project question: can an LLM judge tell that an AI agent's multi-step workflow
failed, or does polished agent wording lead it to approve failed runs? See
`project-design.md`.

## Assignment criteria

1. Peer-reviewed, published 2024 or later.
2. Detailed methodology, evaluation results and conclusions.
3. Evaluation datasets publicly accessible.
4. Code publicly available.

## Selected

| # | Paper | Venue | Role in our project | Code and data | Where in this repo |
|---|---|---|---|---|---|
| 1 | Huang, Bu, Zhou, Qu, Liu, Yang, Xu, Zhao. *An Empirical Study of LLM-as-a-Judge for LLM Evaluation: Fine-tuned Judge Model is not a General Substitute for GPT-4.* | Findings of ACL 2025, pp. 5880 to 5895. https://aclanthology.org/2025.findings-acl.306/ | Hypothesis: fine-tuned judges prefer the better-written wrong answer (LLMBar). | github.com/HuihuiChyan/UnlimitedJudge, no license file; eight public test sets in the repo | Cited only. The mirror was removed from the working tree (D13); its commits remain in the git history. |
| 2 | Zhang, Yin, Zhang, Liu, Han, Zhang, Li, Wang, Wang, Chen, Wu. *Which Agent Causes Task Failures and When? On Automated Failure Attribution of LLM Multi-Agent Systems.* | ICML 2025 (spotlight), PMLR 267. https://proceedings.mlr.press/v267/zhang25cq.html | Gap: judges locate known failures but detection was never tested. | github.com/ag2ai/Agents_Failure_Attribution, MIT; 184 annotated logs | `third_party/who-and-when/` |
| 3 | Yao, Shinn, Razavi, Narasimhan. *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.* | ICLR 2025. https://openreview.net/forum?id=roNSXZpUDN | Implementation: we install, run and verify its code (environments, reward, run loop, fault judge), and its saved runs are our data: matched successes and failures of the same task, objectively labelled. | github.com/sierra-research/tau-bench, MIT; saved trajectories in the repo | Code installed at `59a200c` (`ds340w/requirements-taubench.txt`); `third_party/tau-bench/`, `third_party/tau-bench-judge/` |

All three meet the four criteria. For papers 2 and 3 we cloned the authors'
repositories, confirmed the licenses, and checked the released data against
the numbers in the papers (see `agentic-datasets.md`). Paper 3 became the
implementation parent on 2026-12-04 (`decisions.md`, D14); the verification
of its code is in `parent-verification.md`.

In short: τ-bench is the implementation, Huang et al. the hypothesis and
Who&When the gap.

## Related work (read, not used as parent papers)

| Paper | Why it matters | Why not a parent paper |
|---|---|---|
| Zhuge et al., *Agent-as-a-Judge*, ICML 2025 | Trajectory-aware judging beats single-shot LLM judges on DevAI (90.4% vs 70.8% alignment with humans). Motivates judging whole workflows. | Only 1 of the 165 judged workspaces is public, so judgments cannot be re-run or manipulated. Its DevAI annotations also have small inconsistencies (task 52 has 4 requirements in the instance file and 5 in every judgment file). |
| Tan et al., *JudgeBench*, ICLR 2025 | Objective correctness labels for judges; evaluates each pair in both orders. | Single-turn answers, not agent workflows. Re-analysing its released judge outputs would not produce new observations. |
| Ye et al., *Justice or Prejudice? (CALM)*, ICLR 2025 | Rewrites answer style while keeping content to measure judge bias. Precedent for our manipulation. | Evaluation code not released at the time we checked; single-turn. |
| Shi et al., *Judging the Judges: Position Bias in LLM-as-a-Judge*, IJCNLP-AACL 2025 | Position consistency as a reliability metric. | Paper's own code link had expired; judgment data not released. |

## Rejected

| Paper | Reason |
|---|---|
| Norman, Rivera, Hughes, *Reliability without Validity*, arXiv 2606.19544 (2026) | Unrefereed preprint; code and data "will be released upon publication". |
