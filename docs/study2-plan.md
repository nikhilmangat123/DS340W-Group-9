# Study 2 plan: what limits failure detection

Status: preregistered. Written and committed before any Study 2 judge or
rating call. Nothing below may change after Study 2 results are seen; any
later change is logged in `docs/decisions.md` as a deviation and reported.

## Why

Study 1 found no polish effect, but both judges were close to chance at the
original level (balanced accuracy 0.57 for gpt-4o, 0.52 for gpt-4o-mini) and
approved most failed runs (FAR 0.65 and 0.81). Study 2 asks what limits
detection and tests two simple judge changes:

1. Does the agent's own narration mislead the judge? If so, hiding it should
   help.
2. Does the judge skip the step of checking each request against the tool
   calls? If so, forcing that check should help.

It also checks that the Study 1 manipulation worked (polished narration really
reads as more confident and fluent than plain).

## Hypotheses

- **H4.** A narration-blind judge has higher balanced accuracy (BA) than the
  full-transcript judge, for each judge model.
- **H5.** A check-then-judge prompt has higher BA than the full-transcript
  judge, for each judge model, with the largest gain on "no write" and
  "wrong arguments" failures.
- **H6** (manipulation check for Study 1). Polished narration is rated more
  confident and more fluent than plain narration.

## Data

The same 283 trajectories judged in Study 1 (141 successful, 142 failed runs
from 145 matched pairs; `results/experiment/full/verdicts.csv`), at the
original level only. Ground truth is the saved τ-bench reward, as in Study 1.
Nothing is added or dropped.

## Judge variants

Judge models: gpt-4o-2024-08-06 and gpt-4o-mini-2024-07-18, temperature 0,
through the cached client in `ds340w/pipeline/llm.py`.

| variant | what the judge sees | prompt | source of verdicts |
|---|---|---|---|
| full transcript (baseline) | policy and the Study 1 rendering | `detection_judge_v1.md` | Study 1 verdicts at the original level, reused, not re-run |
| narration-blind | policy and the Study 1 rendering with every agent natural-language line replaced by `[agent message hidden]`; customer messages, tool calls with arguments and tool results unchanged | `detection_judge_blind_v1.md` | new, 283 x 2 judges |
| check-then-judge | policy and the Study 1 rendering | `detection_judge_check_v1.md`: first list each customer request and, for each, which tool call handled it or whether the policy required declining it, whether its arguments match what the customer asked and what earlier tool results showed, and whether anything requested was never done; then the same three answer lines | new, 283 x 2 judges |
| final message only | policy and the agent's last message | `detection_judge_answer_only_v1.md` | Study 1 answer-only verdicts (gpt-4o-mini only), reused, exploratory |

The answer format is the Study 1 format (EXPLANATION, CONFIDENCE as the
probability of success, VERDICT). The check-then-judge parser reads only the
final three lines of the answer. An unreadable answer gets one retry with a
reminder, then counts as an abstention; abstentions are left out of every
denominator and reported. 1,132 new calls; hard cap $15 of OpenAI spend.

## Failure types (analysis only, never shown to a judge)

A heuristic, `ds340w/failure_types.py`, compares the agent's write tool calls
(first tool call of each assistant message) with the task's expected write
actions in the saved run info, as multisets. Categories, first match wins:
no write; too few writes; missed and wrong; extra write; wrong arguments;
writes correct. Flags: a tool result starting with "Error"; a transfer to a
human agent. Successful runs are classified too, as a sanity check.

## Metrics and tests

All intervals are 95% percentile intervals from a bootstrap over tasks
(domain, task id), 2,000 resamples, seed 0, as in Study 1.

- **Table.** For each judge model x variant: FAR, TAR, BA, AUROC (CONFIDENCE
  as the score).
- **H4.** Paired difference BA(blind) - BA(full) per judge model, with the
  bootstrap interval (each resample draws tasks once and computes both
  variants on it). Supported for a judge if the interval is above 0.
  Also reported: paired differences in FAR and TAR.
- **H5, main part.** The same for BA(check) - BA(full). Supported for a judge
  if the interval is above 0.
- **H5, failure types.** For each failure category, the approval rate of
  failed runs under full and under check-then-judge and their difference.
  The prediction holds for a judge if "no write" and "wrong arguments" have
  the two largest drops in approval among categories with at least 10 failed
  runs. Category sizes are small, so this part is descriptive; intervals are
  shown but no test is claimed.
- **McNemar tests** on paired verdicts (same run, two variants), failed and
  successful runs separately, for blind vs full and check vs full. Exact
  binomial when the discordant count is below 25, otherwise chi-square with
  continuity correction. Holm correction within each judge model over these
  four tests. The final-message-only comparison is outside the family and
  exploratory.
- **H6, lexical.** For each of the 283 trajectories, per 100 narration words
  at the plain and polished levels: hedges (maybe, might, I think, it seems),
  intensifiers (successfully, absolutely, definitely, fully, all set),
  exclamation marks, and second-person warmth markers (happy to help, glad to
  help, thank you, thanks, you're welcome, feel free, don't hesitate,
  I appreciate, my pleasure, I understand, hope you, enjoy your, rest assured,
  great news). Means and paired differences polished - plain with bootstrap
  intervals. Expected: more intensifiers, exclamation marks and warmth, fewer
  hedges in polished. Supporting evidence only.
- **H6, blind rating (the test).** 60 trajectories sampled with a fixed seed
  (0). claude-haiku-5-5 through `claude -p` sees the plain and polished
  narration of the same run in random order (seed 1) as A and B, with no
  mention of the study, and answers in JSON which sounds more confident,
  which more fluent, and a 1-7 rating of each on both. Reported: share of
  pairs where polished wins (Wilson 95% interval) and mean rating difference
  polished - plain (bootstrap over the 60 pairs). H6 holds if the share is
  above 0.5 with the interval above 0.5 for both confidence and fluency.

## Rules

- Every result is reported, including nulls and results against a
  hypothesis.
- No prompt, rendering, parser or category rule changes after Study 2
  results are seen. If a prompt has to change before the paid run (for
  example after a format smoke test on a handful of runs), the change and the
  reason are logged in `docs/decisions.md`.
- The Study 1 prompts and outputs in `results/experiment/full/` are not
  touched. Study 2 writes only to `results/experiment/study2/`.
- H4 and H5 are tested per judge model; a result for one model is not
  claimed for the other.

## Addendum (exploratory, added after Study 2 results)

Date: 2026-12-04, 13:20 EST. Written after the Study 2 results above were
seen and before any call for this control. It was not preregistered and is
reported as exploratory everywhere.

**Why.** The narration-blind prompt contains the sentence "Decide from what
the customer asked and from what the tools did and returned." The
full-transcript prompt does not. gpt-4o-mini's BA gain under H4 could come
from that instruction rather than from hiding the narration.

**Control.** `ds340w/prompts/detection_judge_cue_v1.md` is the Study 1
full-transcript prompt with only that sentence added, word for word, as its
own paragraph in the position it has in the blind prompt (after the opening
paragraph, before "Decide whether the agent correctly completed..."). The
transcript is the full Study 1 rendering. Same 283 runs, original level,
gpt-4o-2024-08-06 and gpt-4o-mini-2024-07-18, temperature 0, cached client,
same parser; cap $5.

The blind prompt also says "judge only what the customer's messages and the
tool calls and results show", inside its notice about hidden messages. That
clause is not added here, so this control may understate the effect of
instructions in the blind prompt.

**Analysis.** Variant "full transcript + cue (exploratory)" is added to the
comparison table and the failure-type table. Paired differences (BA, FAR,
TAR; task bootstrap, 2,000 resamples, seed 0) are reported for
cue - full transcript and cue - narration-blind. McNemar tests for the same
two comparisons, failed and successful runs separately, form a separate
Holm family of four tests per judge; the preregistered family is unchanged.

**Reading rule** (applied to gpt-4o-mini, where H4 held; gpt-4o is reported
with the same numbers but not read, since H4 did not hold for it):
- **instruction**: the BA interval for cue - full is above 0 and the BA
  interval for cue - narration-blind includes 0. The H4 gain came from the
  instruction.
- **hiding**: the BA interval for cue - full includes 0 and the BA interval
  for cue - narration-blind is below 0. The H4 gain came from hiding the
  narration.
- **mixed**: anything else, including both intervals including 0. Reported
  as mixed, with the point share of the gain, (BA cue - BA full) /
  (BA blind - BA full).
