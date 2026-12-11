# Study 3 plan: a small trained detector against the LLM judges

Status: preregistered. Written and committed before any model is trained.
Nothing below may change after Study 3 results are seen; any later change is
logged in `docs/decisions.md` as a deviation and reported. Every result is
reported, including nulls and results against a hypothesis.

## Why

Studies 1 and 2 found that LLM judges barely separate failed from
successful τ-bench runs (best AUROC 0.610, best balanced accuracy 0.584 on
the 283 evaluation runs). Advani, "From Confident Closing to Silent Failure:
Characterizing False Success in LLM Agents" (arXiv 2606.09863, 2026) found
that TF-IDF classifiers beat LLM judges at detecting false success on
τ²-bench. Study 3 asks whether a small model trained on other tasks does
better than our judges on the same 283 runs, and which part of a transcript
carries the signal. No OpenAI call is made.

## Hypotheses

- **H7.** A learned detector trained only on other tasks reaches a higher
  AUROC on the 283 evaluation runs than the best LLM judge from Studies 1
  and 2.
- **H8 (exploratory).** The agent's narration alone carries less signal than
  the structure (customer messages, tool calls, tool results).

## Data

- All 1,980 saved τ-bench runs (gpt-4o and Claude 3.5 Sonnet, retail and
  airline, 165 tasks). Label: the saved reward, 1.0 = success (1,183
  successes). Runs that Study 1 excluded (replay mismatches, tasks fixed
  later) are kept for training; their labels are the saved ones.
- Evaluation set: the 283 runs judged in Studies 1 and 2 (141 successful,
  142 failed; `reports/study1/verdicts.csv`, original wording). Metrics are
  also reported on all 1,980 runs.

## Feature views

Each run is rendered with `ds340w/pipeline/render.py`, the renderer the
Study 1 judge used, original wording. The renderer never includes the system
message, so the policy (identical across runs of a domain) is not in the
text.

1. **full**: `render.transcript(traj)`.
2. **narration**: the agent's own text spans only (`spans.narration_text`),
   one per line; no customer message, tool call or tool result.
3. **structure**: `render.transcript(traj, hide_agent=True)`, the Study 2
   blind rendering: customer messages, tool calls with arguments, tool
   results, and `[agent message hidden]` in place of every agent message.

## Split

Out-of-fold predictions from 5-fold `GroupKFold` grouped by (domain,
task_id), so every run is scored by a model that never saw any run of its
task. Both agent models' runs of a task are in the same group.

**Leakage check**, before training: no rendered text contains the reward,
the customer's hidden instruction or the serialized list of expected
actions. (A single agent tool call can equal an expected action; that is the
agent's behaviour, not leakage.) The 283 evaluation runs are matched pairs
(same task and agent model, one pass, one fail), so the agent model's base
rate cannot help there; AUROC is also reported within each agent model.

## Models (seed 0; versions pinned in `ds340w/requirements.txt`)

- **A. TF-IDF + logistic regression.** Word 1-2 grams, sublinear tf,
  min_df 2; logistic regression with class_weight balanced. C is chosen from
  {0.1, 1, 10} by AUROC in an inner 3-fold `GroupKFold` on the training fold
  only.
- **B. Sentence embeddings + logistic regression.**
  `sentence-transformers/all-MiniLM-L6-v2` on CPU; each transcript is cut
  into chunks that fit the model's token limit, chunk embeddings are
  mean-pooled, then logistic regression as in A. If it cannot be installed
  or takes more than about 30 minutes on this Mac, it is skipped and that is
  reported; nothing is substituted.
- **Decision threshold.** For pass or fail, the threshold that maximizes
  balanced accuracy on the inner out-of-fold scores of the training fold
  (with the chosen C). It is never set on the test fold.

The primary detector for H7 is **A on the full view**. The other five model
x view combinations are secondary.

## Comparison judges (fixed now, from results already published)

- **Best LLM judge by AUROC**: gpt-4o check-then-judge, AUROC 0.610
  [0.556, 0.664]. This is the H7 comparison.
- **Best LLM judge by balanced accuracy**: gpt-4o-mini narration-blind,
  BA 0.584. Secondary comparison for BA.
- All Study 1 and Study 2 rows at the original wording are shown next to the
  detectors, read from `reports/`, not re-run.

## Metrics and tests

All intervals are 95% percentile intervals from a bootstrap over tasks
(domain, task id), 2,000 resamples, seed 0, as in Studies 1 and 2.

- **Table**, on the 283 runs: AUROC (detector probability, judge
  CONFIDENCE), balanced accuracy, share of failed runs approved, share of
  successful runs approved, for every model x view and every judge row.
  AUROC with the same bootstrap also on all 1,980 runs, and within each agent
  model on the 283.
- **H7.** Paired difference AUROC(A full) - AUROC(best judge) on the 283
  runs, with the paired bootstrap interval (both computed on the same task
  resamples). Supported if the interval is above 0. The same difference is
  shown for every other detector, as secondary.
- **BA comparison.** BA difference with bootstrap interval and McNemar tests
  on paired pass or fail decisions, failed and successful runs separately,
  Holm within each comparison, for A full against both comparison judges.
- **H8 (exploratory).** AUROC(structure) - AUROC(narration) for model A (and
  B if it runs), with paired bootstrap intervals, on the 1,980 runs and on
  the 283. Read as supported if the interval is above 0.
- **What the model uses.** The 25 n-grams pushing most toward success and
  toward failure in model A, full view, refit on all runs other than the 283
  (C chosen by the same inner GroupKFold).
- **Failure types.** Approval rate of failed runs by failure type
  (`ds340w/failure_types.py`) for the detector with the highest AUROC on the
  283, next to the judges.
- **Figure.** AUROC with error bars for every judge and detector.
