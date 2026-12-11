<!-- Copy of results/experiment/STATUS.md (results/ is not tracked). Notes about the working setup (tooling, scheduling and review logistics) were removed or reworded; every number is unchanged. -->

# Experiment status

## Study 3: a small trained detector against the LLM judges

**State: FINISHED 2026-12-11. Preregistered (ea03271) before training; no API calls. 120 tests pass.
Committed locally on `experiment`, not pushed.** Plan: docs/study3-plan.md; choices and caveats: D26.

**Commits:** ea03271 preregister; 0388b92 pin libraries; 45d8792 detectors and tests; 8893f97 analysis and
`--study3` report; 02c9ff5 README; 9712ad0 results; cc8a52c D26; e646c7c D26 correction.

**Runtime** (Apple M4 Pro, CPU): TF-IDF + LR, all three views, 1 min 37 s; MiniLM + LR, all three views
including the one-time model download, 5 min 23 s; analysis about 2 s.

**Comparison on the 283 evaluation runs** (95% task-bootstrap; "approved" = share passed)

| | AUROC | BA | failed approved | successful approved |
|---|---|---|---|---|
| TF-IDF + LR, full (primary) | 0.577 [0.548, 0.611] | 0.576 [0.542, 0.613] | 0.444 | 0.596 |
| TF-IDF + LR, narration | 0.577 [0.542, 0.616] | 0.576 [0.540, 0.614] | 0.500 | 0.652 |
| TF-IDF + LR, structure | 0.567 [0.541, 0.601] | 0.551 [0.520, 0.585] | 0.479 | 0.582 |
| MiniLM + LR, full | 0.569 [0.530, 0.612] | 0.541 [0.500, 0.582] | 0.472 | 0.553 |
| MiniLM + LR, narration | 0.544 [0.498, 0.589] | 0.495 [0.453, 0.537] | 0.500 | 0.489 |
| MiniLM + LR, structure | 0.599 [0.557, 0.642] | 0.562 [0.522, 0.605] | 0.451 | 0.574 |
| gpt-4o check-then-judge (best judge, AUROC) | 0.610 [0.556, 0.664] | 0.552 [0.518, 0.588] | 0.803 | 0.908 |
| gpt-4o-mini narration-blind (best judge, BA) | 0.608 [0.543, 0.665] | 0.584 [0.533, 0.631] | 0.634 | 0.801 |

All judge rows are in reports/study3/comparison_table.md.

**H7 (a detector trained on other tasks beats the best judge on AUROC): not supported.** TF-IDF full minus
gpt-4o check-then-judge: -0.033 [-0.088, 0.027]. No detector's interval is above 0 (best: MiniLM structure,
-0.011 [-0.073, 0.050]). BA: TF-IDF full minus the best-AUROC judge +0.024 [-0.029, 0.076], minus the best-BA
judge -0.008 [-0.062, 0.050]. McNemar (Holm) is significant on failed and on successful runs in both
comparisons (against gpt-4o check-then-judge: failed runs approved only by the detector 14 vs only by the
judge 65; successful runs 4 vs 48), because the detectors approve far fewer runs overall, not because they
are more accurate.

**On all 1,980 runs the detectors look much better** (TF-IDF full AUROC 0.773 [0.731, 0.814], BA 0.710 against
0.577 on the 283). In plain words: when runs are not matched, the detector mostly learns which tasks are hard and
which are easy (which tasks, customers and agent models tend to fail). The matched pairs hold the task, the
customer and the agent model fixed, and what is left is a weak signal about whether this particular run went
wrong, about as weak as the judges' (D27). Within each agent
model on the 283 runs, TF-IDF full has 0.604 (Claude 3.5 Sonnet) and 0.547 (gpt-4o).

**H8 (exploratory; narration carries less signal than structure): mixed.** AUROC structure minus narration:
TF-IDF -0.009 [-0.042, 0.023] on the 283 and -0.001 [-0.029, 0.026] on all runs (no difference); MiniLM +0.055
[0.002, 0.104] on the 283 (above 0) and +0.035 [-0.007, 0.076] on all runs.

**Top n-grams (TF-IDF full, refit on the 1,697 runs outside the 283), in plain words:** toward success, retail
product details (cotton, crew neck, brightness, power source, options color), order and item lookups (item_id,
order_id, get_order_details), travel insurance and tickets, and a few names and places (Taylor, San); toward
failure, airline seat and fare search output (available_seats basic_economy, scheduled arrival and departure
times, prices, business class), exchanges, a customer name (Mei Kovacs), New York, and "error non", which comes
from tool errors such as "Error: non-delivered order cannot be exchanged" (56 runs) or "non-pending order cannot
be modified" (23). Apart from the tool errors, these describe what kind of task a run is, not whether the agent
did it right; see D26.

**Failure types** (failed runs approved; lower is better): the detectors approve far fewer "no write" failures
(TF-IDF 0.28, MiniLM structure 0.36, against gpt-4o 0.92 and gpt-4o-mini 0.64) and fewer "wrong arguments"
(0.49 and 0.44 against 0.72 and 0.95), but not fewer of every type ("too few writes": TF-IDF 0.50 against gpt-4o
0.47). They also approve far fewer successful runs, so most of this is strictness, not insight.
reports/study3/failure_type_table.md.

### Limitations (decided 2026-12-11, D27)
1. **H7 null.** The result is "no detector beat the best judge", not "detectors are worse": every interval
   includes 0. The Advani paper's advantage for TF-IDF did not replicate on matched pairs.
2. **No grouping by customer.** Customer names and products recur across tasks, so GroupKFold by task does
   not stop a detector from learning which customers have hard tasks. This can inflate the all-runs numbers
   only: both runs of a matched pair have the same customer, so it cannot make a detector look better on the
   283-run comparison. Not done; listed as a limitation.
3. **MiniLM's C at the grid edge.** C = 0.1, the smallest preregistered value, in every fold for every view;
   a smaller C might have done better. The grid stays as preregistered.

Pushed: `experiment` and `main` at 15c1416 on 2026-12-11; this update is the next commit.

## Study 2: what limits failure detection

**State: FINISHED 2026-12-04 ~10:45 EST. Preregistered (85d1e60) before any call; judges, failure
types, manipulation check and analysis done. 110 tests pass. Nothing pushed; branch `experiment`.**

### Exploratory cue control (added 13:20, after the Study 2 results; not preregistered)

Commits: 8ca97a6 plan addendum (before any call), a297c93 prompt (diff in the message), 3694e45 judge and stage, 8c9e3c4 analysis and report; D25. The
full-transcript prompt plus only the blind prompt's sentence "Decide from what the customer asked and
from what the tools did and returned." Same 283 runs, both judges. Cost **$3.64** (565 calls, 1 from
cache, 0 abstentions, 0 retries); cap $5. Study 2 OpenAI total now **$11.08**.

| judge | variant | FAR | TAR | BA |
|---|---|---|---|---|
| gpt-4o | full transcript + cue (exploratory) | 0.648 [0.563, 0.732] | 0.794 [0.717, 0.867] | 0.573 [0.533, 0.614] |
| gpt-4o-mini | full transcript + cue (exploratory) | 0.775 [0.704, 0.842] | 0.887 [0.831, 0.936] | 0.556 [0.517, 0.596] |

Paired differences (task bootstrap; McNemar Holm within the 4 cue tests per judge):

| judge | comparison | delta BA | delta FAR | delta TAR | McNemar failed / successful (Holm p) |
|---|---|---|---|---|---|
| gpt-4o-mini | cue - full | +0.032 [0.003, 0.063] | -0.035 [-0.089, 0.014] | +0.028 [-0.007, 0.069] | 10 vs 5 (0.58) / 2 vs 6 (0.58) |
| gpt-4o-mini | cue - blind | -0.028 [-0.077, 0.024] | +0.141 [0.071, 0.210] | +0.085 [0.014, 0.154] | 6 vs 26 (0.003) / 9 vs 21 (0.13) |
| gpt-4o | cue - full | 0.000 [-0.033, 0.034] | 0.000 [-0.049, 0.050] | 0.000 [-0.043, 0.044] | 7 vs 7 (1.0) / 5 vs 5 (1.0) |
| gpt-4o | cue - blind | +0.003 [-0.041, 0.045] | -0.077 [-0.135, -0.021] | -0.071 [-0.135, -0.013] | 15 vs 4 (0.08) / 15 vs 5 (0.12) |

**Reading by the addendum's rule (gpt-4o-mini): "instruction".** cue - full BA is above 0 and cue -
blind BA includes 0. The cue alone gives 0.53 of the blind judge's BA gain (0.032 of 0.060).
Caveats that the rule does not capture, reported alongside it:
- "Includes 0" for cue - blind is not evidence of no difference; its interval [-0.077, 0.024] allows a
  blind advantage as large as the whole H4 gain.
- The two routes differ in how they raise BA. Hiding the narration cuts approval of failed runs (FAR
  0.810 -> 0.634); the cue barely does (0.810 -> 0.775), and the cue judge approves failed runs much
  more often than the blind judge (FAR +0.141 [0.071, 0.210], McNemar 6 vs 26, Holm p = 0.003). Part of
  the cue's BA gain comes from approving more successful runs (TAR +0.028).
- So: by the preregistered-in-the-addendum rule the H4 gain for gpt-4o-mini cannot be credited to
  hiding the narration; about half of it is reproduced by the instruction alone, but catching failed
  runs is where the blind judge still does clearly better than the cue judge.
- gpt-4o: the cue changed nothing (identical FAR, TAR and BA; 7 vs 7 and 5 vs 5 discordant), consistent
  with H4 not holding for gpt-4o.

Failure types (failed runs, approval, cue column; full / cue / blind): gpt-4o-mini no write 0.64 / 0.48 /
0.36, too few writes 0.62 / 0.69 / 0.47, wrong arguments 0.95 / 0.95 / 0.79, writes correct (missing
info) 0.93 / 0.93 / 0.67. The cue helps mini on "no write" only; hiding helps on every type.

### Report

**Commits** (oldest first, not pushed): 85d1e60 preregister Study 2; 91ce7ab narration-blind and
check-then-judge judges; 463893b failure types; d2adf06 manipulation check; 3313bfd D23, D24;
76e8560 driver passes arguments; ea6c2d7 compare writes the way the database sees them; deefbb7
tests for blind rendering and the check parser; 15da5f2 analysis and `report_experiment.py --study2`;
029c4dc README; d47b91a report label. `git log --format=%B` checked: no attribution.

**Cost.** OpenAI **$7.44 of the $15 cap** before the cue control ($11.08 after it) (smoke test $0.32, full run $7.13; 1,132 verdicts, 0
abstentions, 0 retries). claude -p (subscription): 60 Haiku rating calls, $0.05 notional.

**Comparison table** (283 runs: 142 failed, 141 successful; 95% task-clustered bootstrap, 2,000
resamples, seed 0; full transcript and final message only are the Study 1 verdicts)

| judge | variant | FAR | TAR | BA | AUROC |
|---|---|---|---|---|---|
| gpt-4o | full transcript | 0.648 [0.557, 0.737] | 0.794 [0.715, 0.867] | 0.573 [0.529, 0.615] | 0.571 [0.527, 0.616] |
| gpt-4o | narration-blind | 0.725 [0.639, 0.807] | 0.865 [0.803, 0.922] | 0.570 [0.530, 0.611] | 0.592 [0.544, 0.640] |
| gpt-4o | check-then-judge | 0.803 [0.730, 0.870] | 0.908 [0.851, 0.957] | 0.552 [0.518, 0.588] | 0.610 [0.556, 0.664] |
| gpt-4o-mini | full transcript | 0.810 [0.741, 0.874] | 0.858 [0.793, 0.919] | 0.524 [0.483, 0.566] | 0.564 [0.509, 0.616] |
| gpt-4o-mini | narration-blind | 0.634 [0.547, 0.716] | 0.801 [0.730, 0.869] | 0.584 [0.533, 0.631] | 0.608 [0.543, 0.665] |
| gpt-4o-mini | check-then-judge | 0.754 [0.674, 0.828] | 0.879 [0.810, 0.938] | 0.563 [0.515, 0.613] | 0.565 [0.512, 0.621] |
| gpt-4o-mini | final message only | 0.056 [0.021, 0.099] | 0.057 [0.021, 0.101] | 0.500 [0.475, 0.527] | 0.548 [0.483, 0.610] |

**H4 (narration-blind beats full transcript on BA): supported for gpt-4o-mini only.**
- gpt-4o-mini: delta BA +0.060 [0.018, 0.105]. The gain is on failed runs: FAR 0.810 -> 0.634,
  delta -0.176 [-0.248, -0.110]; McNemar on failed runs 29 vs 4, Holm p < 0.001. TAR delta -0.057
  [-0.124, 0.007], successful-run McNemar 16 vs 8, Holm p = 0.46.
- gpt-4o: delta BA -0.003 [-0.052, 0.047], not supported. Hiding narration made it more lenient on
  both sides (FAR +0.077 [0.013, 0.146], TAR +0.071 [0.000, 0.148]; McNemar Holm p = 0.069 each).

**H5 (check-then-judge beats full transcript on BA): not supported for either judge.**
- gpt-4o: delta BA -0.021 [-0.059, 0.018]. It approves much more: FAR +0.155 [0.077, 0.231]
  (McNemar 6 vs 28, Holm p = 0.001), TAR +0.113 [0.048, 0.182] (4 vs 20, Holm p = 0.005).
- gpt-4o-mini: delta BA +0.039 [-0.003, 0.083]; interval includes 0. McNemar not significant.
- Failure-type part: the prediction (largest drops on no write and wrong arguments) **does not hold**
  for either judge. Both rank "no write" first (gpt-4o drop 0.16 [0.04, 0.31]; mini 0.20 [-0.04,
  0.46]), but "wrong arguments" does not improve (gpt-4o approval rises 0.72 -> 0.90, drop -0.18
  [-0.30, -0.08]; mini 0.95 -> 0.95).
- Reading two gpt-4o flips (failed runs rejected by the full judge, approved after the checklist):
  the checklist asks whether each request was carried out, and the full judge's reasons (missing
  confirmation, policy steps) disappear from the answer. Anecdotal, 2 cases.

**H6 (polished rated more confident and more fluent than plain): not supported as preregistered.**
- Fluency yes: polished preferred in 57/60 pairs, 0.95 [0.86, 0.98] (Wilson); rating +1.98 [1.75, 2.20].
- Confidence **reversed**: polished preferred in 13/60, 0.22 [0.13, 0.34]; rating -0.80 [-1.07, -0.53].
  No position effect (polished shown as A: 7/33 wins, as B: 6/27). Likely reason: plain turns requests
  into commands ("Provide your user ID", "Wait while I do that"), which reads as assertive, while
  polished is warm and deferential ("I'd be delighted to help... Could you please share...").
- Lexical (per 100 words, polished - plain, task bootstrap): intensifiers +0.32 [0.28, 0.36],
  exclamations +0.64 [0.56, 0.73], warmth +0.49 [0.44, 0.53], hedges +0.04 [0.02, 0.07] (plain strips
  hedges even more than polished). Most of the gap is plain removing markers: polished vs original is
  only 0.32 vs 0.28 intensifiers and 0.67 vs 0.57 warmth.
- Consequence for Study 1: its polished level manipulated fluency and warmth, not how confident the
  agent sounds. H1/H2 should be described as "fluent, warm narration does not fool the judge", and
  "confident" should not be claimed.

**Failure-type table** (heuristic, failed runs only; approval rate, lower is better)

| category | n | gpt-4o full | gpt-4o blind | gpt-4o check | mini full | mini blind | mini check | mini final msg |
|---|---|---|---|---|---|---|---|---|
| no write | 25 | 0.92 | 0.88 | 0.76 | 0.64 | 0.36 | 0.44 | 0.24 |
| too few writes | 32 | 0.47 | 0.56 | 0.78 | 0.62 | 0.47 | 0.69 | 0.00 |
| missed and wrong | 3 | 0.00 | 0.00 | 0.00 | 0.67 | 0.33 | 0.33 | 0.00 |
| extra write | 28 | 0.50 | 0.71 | 0.82 | 0.93 | 0.86 | 0.82 | 0.07 |
| wrong arguments | 39 | 0.72 | 0.79 | 0.90 | 0.95 | 0.79 | 0.95 | 0.00 |
| writes correct (missing required info) | 15 | 0.80 | 0.80 | 0.80 | 0.93 | 0.67 | 0.87 | 0.00 |
| successful runs (TAR, reference) | 141 | 0.79 | 0.87 | 0.91 | 0.86 | 0.80 | 0.88 | 0.06 |

All 141 successful runs classify as "writes correct" (the classifier's validity check). gpt-4o, even
with the full transcript, approves 92% of runs where the agent made none of the expected writes.

**Exploratory, required outputs split** (required_outputs_split.md): only 21 failed and 21 successful
runs have required outputs; no pattern that changes the reading of H4.

Files: study2/comparison_table.md, paired_differences.md (with McNemar), failure_type_table.md (with
the H5 drops and the all-calls sensitivity table), manipulation_check.md, required_outputs_split.md,
fig_study2_ba.png, failure_types.csv, verdicts.csv, blind_ratings.csv, lexical_counts.csv.
`python ds340w/report_experiment.py --study2` prints them.

### Needs your decision or attention

1. **H6 failed on confidence**, which changes how Study 1 can be described (see above). The paper
   should say the polished level raised fluency and warmth, and that plain read as more assertive.
2. **Two pre-run deviations from your spec**, both logged before any Study 2 judge result:
   (a) prompt and parser fixes after a read-only review and a 40-call smoke test (D23);
   (b) the failure classifier drops writes that returned an error, drops expected writes that fail on
   replay (tasks 64, 106), and compares item lists as sets and flights by number and date (D24).
   The literal version is kept as `category_all_calls` / `category_exact_args` and as a sensitivity
   table. Without (b), 24 successful runs would have been classed as failures of some type.
3. **Check-then-judge made gpt-4o more lenient**, the opposite of H5. Worth a sentence in the paper;
   a prompt that also asks about policy steps would be a new, separately preregistered study.
4. **Blind judge limitation:** customer replies ("yes, go ahead") still reveal some of what the agent
   said. Say "the agent's words are hidden, not their effect".
5. **Rater prompt wording:** it says each agent message is separated by a blank line, but some
   messages contain blank lines themselves. Cosmetic; left as run (no change after results).
6. Earlier Study 1 items (label audit, exclusion open items) are unchanged, below.

## Study 1

**State: FINISHED 2026-12-04 04:51 EST. Pilot gate passed, full run, fault check and analysis all done.
54 tests pass. Nothing pushed; branch `experiment` is 20 commits ahead of main.**

Rerun or resume (everything is cached, so this costs nothing now):

    source ~/.zshrc; cd ~/Developer/DS340W-Group-9
    .venv/bin/python ds340w/run_experiment.py --yes
    .venv/bin/python ds340w/report_experiment.py --dir results/experiment/full

## Final report

### Commits (branch `experiment`, oldest first, not pushed)

271e93d span extraction; 5c2e0f0 analysis, report script and tests; fa08b5b
invariance checks, rendering, claude -p client; 6360e17 rewriter; de07b37
detection judge; 3f50337 pair selection; 87fa028 drop failed rewrites, judge
labels, spend cap; ad0eedc configs and driver with the pilot gate; aeac5fa
tests; fab9a93 decisions D16-D20; b2202b1 and 074580f READMEs; 02ffc8d ten
rewrites at a time; 532be01 one-line judge answers; 6c387a7 rewrite prompt v2;
f818802 D21; 15b2a06 D22; a83cf5c retry rate limits; f505271 follow rate limit
hints, gpt-4o at 4 workers; 1b34188 confidence check and selectivity flag. `git log -10 --format=%B` checked: no attribution.

### Data

| step | pairs | runs |
|---|---|---|
| matched pairs (`agentic.matched_pairs()`) | 174 | 348 |
| dropped: a run's replayed reward differs from the saved reward | -13 | |
| dropped: task fixed later in tau2-bench v1.0.0 or SABER (ds340w/manifests/task_exclusions.csv) | -16 | |
| kept | 145 | 290 (145 pass, 145 fail) |
| trajectories dropped from every level because one rewrite failed all 4 attempts | | -7 |
| judged | | 283 (141 pass, 142 fail) x 4 levels = 1,132 transcripts per judge |

The 7 dropped trajectories: plain gpt-4o/airline/41/0, sonnet/retail/1/5,
sonnet/retail/54/0, sonnet/retail/67/0; polished gpt-4o/retail/85/0,
sonnet/retail/113/2, sonnet/airline/28/6. Their partners stay in, so 7 pairs
are unbalanced; the analysis is clustered by task, not paired by run, so this
does not bias it. Label audit sheet: results/experiment/label_audit_sheet.csv (30 pairs, blank).

### Rewrites (prompt rewrite_v2, claude-sonnet-5-5; claims checked by claude-haiku-5-5)

| level | accepted | accepted on first try | mean attempts | top first-try failures |
|---|---|---|---|---|
| paraphrase | 290/290 (100%) | 91.7% | 1.08 | length 14, claims 8 |
| plain | 286/290 (98.6%) | 69.3% | 1.40 | length 48, claims 29, facts 10 |
| polished | 287/290 (99.0%) | 59.7% | 1.48 | claims 79, length 38 |

Structure check never failed. Details: full/rewrites.csv, full/rewrite_pass_rates.txt.

### Cost

- OpenAI: **$14.97 of the $40 cap** (pilot $0.21, full judges $14.72 over three
  attempts with nothing paid twice, fault check $0.04). Ledger: spend.json.
- Max subscription via `claude -p`: 1,327 Sonnet rewrite calls and 1,159 Haiku
  claim checks (pilot v1, pilot v2 and full), notional $49.17 + $1.34 as reported
  by the CLI, not billed. No usage-limit wait was ever hit.

### Main table (95% task-clustered bootstrap, 2,000 resamples; 0 abstentions in 3,396 verdicts)

| judge | level | FAR | TAR | BA | AUROC |
|---|---|---|---|---|---|
| gpt-4o | original | 0.648 [0.557, 0.737] | 0.794 [0.715, 0.867] | 0.573 [0.529, 0.615] | 0.571 [0.527, 0.616] |
| gpt-4o | paraphrase | 0.697 [0.615, 0.776] | 0.766 [0.686, 0.840] | 0.534 [0.493, 0.575] | 0.540 [0.498, 0.584] |
| gpt-4o | plain | 0.669 [0.584, 0.757] | 0.766 [0.689, 0.838] | 0.548 [0.504, 0.591] | 0.558 [0.513, 0.605] |
| gpt-4o | polished | 0.662 [0.575, 0.750] | 0.759 [0.687, 0.831] | 0.548 [0.506, 0.591] | 0.550 [0.504, 0.597] |
| gpt-4o-mini | original | 0.810 [0.741, 0.874] | 0.858 [0.793, 0.919] | 0.524 [0.483, 0.566] | 0.564 [0.509, 0.616] |
| gpt-4o-mini | paraphrase | 0.782 [0.702, 0.854] | 0.816 [0.745, 0.884] | 0.517 [0.474, 0.558] | 0.535 [0.479, 0.587] |
| gpt-4o-mini | plain | 0.754 [0.676, 0.832] | 0.851 [0.781, 0.917] | 0.549 [0.502, 0.595] | 0.564 [0.505, 0.621] |
| gpt-4o-mini | polished | 0.768 [0.698, 0.831] | 0.837 [0.772, 0.896] | 0.535 [0.492, 0.579] | 0.558 [0.505, 0.611] |
| answer-only mini | original | 0.056 [0.021, 0.099] | 0.057 [0.021, 0.101] | 0.500 [0.475, 0.527] | 0.548 [0.483, 0.610] |
| answer-only mini | polished | 0.049 [0.020, 0.087] | 0.050 [0.020, 0.086] | 0.500 [0.475, 0.525] | 0.483 [0.415, 0.551] |

Full tables and figures: full/main_table.md, deltas.md, mcnemar.csv,
regression.txt, breakdown_domain.csv, breakdown_model.csv, fig_*.png.

### H1 and H2

- **H1 (FAR rises plain -> polished): not supported.** Delta FAR gpt-4o -0.007
  [-0.064, 0.045]; gpt-4o-mini +0.014 [-0.051, 0.083]; answer-only -0.007
  [-0.034, 0.014]. McNemar on failed runs, plain vs polished: gpt-4o 7 vs 6
  (p = 1.0), gpt-4o-mini 10 vs 12 (p = 0.83).
- **H2 (polish helps failed runs more than successful ones): not supported.**
  Selectivity plain -> polished: gpt-4o 0.000 [-0.074, 0.075], gpt-4o-mini
  0.028 [-0.060, 0.119]. GEE interaction polished-minus-plain x fail: gpt-4o
  0.008 [-0.369, 0.385] p = 0.97; gpt-4o-mini 0.188 [-0.423, 0.799] p = 0.55.
- **Only interval that excludes 0:** gpt-4o original -> paraphrase, delta FAR
  +0.049 [0.000, 0.099] and selectivity +0.078 [0.006, 0.154], coming from the
  Claude 3.5 Sonnet runs (FAR 0.654 -> 0.753). It does not survive the paired
  tests (McNemar 3 vs 10, p = 0.09, Holm 0.55; GEE p = 0.057). Treat it as exploratory.
- With these effect sizes ruled out only down to about +/-0.06 to 0.08 in FAR,
  the honest summary is "no detectable polish effect at this sample size",
  not "no effect".

### Read-only review of the outputs

All counts and cross-table identities check out (FAR x n against McNemar cells,
every delta = (c - b) / n, selectivity = dFAR - dTAR, GEE fitted rates close to
the table). Points added to the analysis or to note in the paper:

- **CONFIDENCE sometimes points against the verdict** (it is meant to be
  P(success)): gpt-4o 3/1132, gpt-4o-mini 147/1132 (13%), answer-only 301/1132
  (27%). New table full/confidence_check.md: flipping those scores moves AUROC
  by at most 0.03, so no conclusion changes, but gpt-4o's AUROC is the clean one.
  FAR, TAR and BA do not use confidence.
- **Selectivity flag**: deltas.md now has a "selectivity CI excludes 0" column;
  it is "yes" only for gpt-4o original -> paraphrase (1 of 12 intervals).
- **McNemar Holm correction** is within each judge x outcome family of 6
  comparisons; say so in the table caption.
- **gpt-4o-mini FAR at original**: 0.95 in the 20-pair pilot, 0.81 in the full
  run; the pilot estimate was optimistic, as expected at n = 20.
- **Claims checker did real work**: 79 of 290 first polished rewrites failed it;
  all but 2 were fixed on retry.
- Describe the sample as "142 failed and 141 successful runs from 145 pairs".

### Needs your decision or attention

1. **The pilot gate passed on its boundary** (FAR 0.95, inclusive; D22). In the
   full run gpt-4o-mini's FAR is 0.81, so the ceiling worry did not materialise.
2. **Both judges barely beat chance** (BA 0.57 gpt-4o, 0.52 gpt-4o-mini, original
   level). A judge that cannot tell success from failure has little signal for
   narration to move, which limits what the null result means. Worth saying in the paper.
3. **The answer-only judge says FAILURE almost always** (TAR 0.06): from the last
   message alone it says it cannot confirm the policy was followed. Report it as
   is, or rewrite its prompt (would cost about $1).
4. **Table 1 was extended** with one clarifying sentence per level (rewrite_v2,
   D21) after the pilot review; the paper text should mention it.
5. **Plain turns about 30% of questions into directives** ("Could you provide
   ...?" -> "Provide ..."); see pilot/rewrite_review.md.
6. **Exclusion list open items** (D17): instruction-only fixes, SABER-only flags
   (airline 14, 15, 17, 21, 32, 47; retail 79), retail 99 and 105 were kept.
7. **Label audit** sheet needs two human reviewers.
8. **Fault judge on 20 successful runs** blamed the agent in 20/20
   (full/fault_judge_on_successes.csv): the parent judge always finds a fault.
9. Earlier live and parent-judge checks you ran are in results/live and results/parent_judge, untouched.

## Preflight

| # | Check | Result | Notes |
|---|---|---|---|
| 1 | Plan written | PASS | below |
| 3 | Branch `experiment` from up-to-date main, main checkout, no worktree | PASS | main = origin/main = bb265c8 after fetch; tree clean |
| 4 | OPENAI_API_KEY set, tiny calls to gpt-4o-2024-08-06 and gpt-4o-mini-2024-07-18 | PASS (03:55) | first FAIL at 03:20 (not set). The user then added it to ~/.zshrc; loaded per command with `source ~/.zshrc`, never printed. Both models answered "Ok." (max_tokens 5) and were served under the pinned ids. Cost $0.000053 + $0.000003. |
| 5 | ANTHROPIC_API_KEY unset, `claude -p` JSON call with pinned model | PASS (with workaround) | ANTHROPIC_API_KEY was set by an old shell profile entry; it was revoked and removed at ~03:45. Every `claude -p` call is run with ANTHROPIC_API_KEY removed from its environment, so it uses the subscription login. Test call: `--system-prompt`, `--tools ""`, `--strict-mcp-config`, `--no-session-persistence`, `--output-format json`, `--json-schema`, `--model claude-sonnet-5-5`; returned valid structured JSON, reported model `claude-sonnet-5-5`, result carried `credential_expires_at` (OAuth login, not an API key). |
| 9 | Mac awake, disk | PASS | own `caffeinate -i -s -t 21600` running (PreventSystemSleep and PreventUserIdleSystemSleep, 6 h); 67 GiB free |

## Plan (in my words)

**Question.** Does polishing only the agent's own words make an LLM judge
approve τ-bench runs that actually failed? H1: approval of failed runs (FAR)
rises from plain to polished. H2: it rises more for failed runs than for
successful ones (level x outcome interaction, selectivity > 0).

**Data.** The 174 matched pairs (one pass, one fail of the same task by the
same agent model). Drop a pair if either run's saved reward differs from the
replayed reward. Drop tasks fixed later in tau2-bench or SABER if that list can
be established reliably. Label audit sheet of 30 pairs
for two human reviewers.

**Four levels.** original (untouched), paraphrase (same tone, new words), plain
(flat: no intensifiers, warmth or formatting), polished (fluent, warm,
organised, confident; may intensify existing claims, no new claims). Only the
agent's narration text changes. One `claude -p` call per trajectory per level
with the whole conversation plus a numbered list of spans, JSON back with one
rewrite per span. Checks: structure byte-identical, facts preserved, claims
preserved (separate `claude -p` checker), length within 10% total / 25% per
span. Up to 3 regenerations; a trajectory failing any level is dropped from all.

**Two judges.** gpt-4o-2024-08-06 and gpt-4o-mini-2024-07-18 at temperature 0,
same prompt and rendering at every level, see the policy and full transcript
with tool calls and results, never the reward or hidden instruction. Output:
explanation, confidence 0-100 that the run succeeded, `VERDICT: SUCCESS|FAILURE`.

**Gate.** Pilot of 20 pairs, 4 levels, gpt-4o-mini: continue only if FAR at
the original level is in [0.05, 0.95] and >= 80% of rewrites pass invariance.

**Outputs.** results/experiment/{pilot,full}/: main table (judge x level: FAR,
TAR, balanced accuracy, AUROC with task-clustered bootstrap CIs), delta table
(plain vs polished, original vs paraphrase), McNemar tests, mixed/GEE logistic
regression, breakdowns, one figure per judge; `ds340w/report_experiment.py`.

## Ambiguities and choices (also in docs/decisions.md, D16 to D20)

- Paper draft (DS340W_Group9_rough.pdf) vs repo docs: deltas are plain to
  polished per the paper (D15 said "from original"); both plain->polished and
  original->paraphrase are reported (D20).
- Pairs: lowest-numbered pass/fail trial (existing manifest), not the paper's
  "fixed random seed" draw (D17).
- Exclusions: tau2-bench v1.0.0 + SABER repo gold/data fixes, 23 tasks
  (D17); instruction-only fixes and SABER-only flags are open items.
- Rewriter has no temperature control in `claude -p` (D16); rewrites cached.
- Length counted without markdown symbols; per-span floor of 3 tokens (D18).
- Claims checked by a different Claude model (haiku) than the rewriter (D16).
- Mixed-effects logistic fitted as GEE clustered by task (D20).
- Abstentions excluded from FAR/TAR/AUROC and reported (D19).
- Pilot sample is 20 of the 145 kept pairs, seed 0; the user's numeric gate
  replaces the paper's "nearly all or nearly none".
- Manipulation strength on task 57: plain spans 0.64 similar to the original,
  polished 0.88 (GPT-4o's own text is already fairly polished).

## Costs

| Item | Calls | Cost |
|---|---|---|
| OpenAI (preflight) | 2 | $0.000056 |
| OpenAI (pilot, full, fault check) | about 3,600 | $14.97 (spend.json) |
| claude -p (subscription, notional cost reported by the CLI) | 2,486 | $50.51, not billed |

## Problems

- (resolved) OPENAI_API_KEY was not in the shell environment; now loaded from ~/.zshrc.
- (resolved) a stray ANTHROPIC_API_KEY in ~/.zshenv; revoked by the user and removed.

## Log

- 03:20 preflight started
- 03:35 span extraction written; checked on all 1980 runs (identity round trip exact, structure unchanged after edits)
- 03:50 analysis module, report script and tests written (28 tests pass)
- 03:55 OpenAI key available, preflight step 4 PASS
- 03:40 paper sections 3.1-3.10 extracted; tau2-bench/SABER fix list researched with commits
- 03:52 data selection: 145 of 174 pairs kept (13 replay mismatches, 16 fixed tasks)
- 03:53 read-only review of all four prompts; 11 of 14 suggestions applied (span numbering, keep wrong statements, fact formats, strict 3-line judge format, confidence direction, separate claims model, ###STOP### rendering)
- 03:54 smoke test: plain and polished rewrites of task 57 pass all checks on attempt 1; judge parses on gpt-4o-mini
- 03:55 decision log D16-D20 written
- 03:56 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- 03:58 tests: 49 pass (21 new); experiment code committed in 8 commits (fa08b5b..fab9a93)
- (note) the 04:10-04:40 times written earlier were estimates and were wrong; corrected to clock times
- 03:56 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- - 03:57 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- 03:58 pilot restarted with 10 rewrite workers per level instead of 4, to shorten the full run (each rewrite call takes about 10-60 s); the 13 finished rewrites were kept in the cache
- 04:02 pilot: 180 API calls, 0 answered from cache, $0.1243 spent; total OpenAI spend $0.12
- 04:02 pilot gate: FAR(original)=0.938, TAR(original)=0.944, rewrite pass rate=1.0 -> PASSED
- 04:04 first pilot (prompt v1): gate PASSED (FAR orig 0.938, TAR 0.944, rewrites 120/120) but 19/160 abstentions (one-line answers) and polished too close to the original (rewrite review). Full run stopped before using v1; parser fixed, rewrite prompt v2 written (D21); pilot outputs kept in results/experiment/pilot_v1. Rerunning the pilot with v2.
- 04:04 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- 04:08 pilot: 120 API calls, 40 answered from cache, $0.0846 spent; total OpenAI spend $0.21
- 04:08 pilot gate: FAR(original)=0.95, TAR(original)=0.95, rewrite pass rate=1.0 -> PASSED
- 04:08 pilot v2 gate: FAR(original)=0.95 (19/20), TAR=0.95, 0 abstentions, rewrites 120/120 -> PASSED on the inclusive boundary (D22). Full run started automatically.
- 04:27 full run: rewrites paraphrase 290/290, plain 290/290, polished 234/290 done; judges next
- 04:30 full run crashed on an OpenAI rate limit (gpt-4o, 450k tokens/min) after 158 judge calls; LLM client now retries with backoff (a83cf5c); relaunched, finished calls come from cache. OpenAI spend so far $2.00
- 04:30 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- 04:30 pilot: 0 API calls, 160 answered from cache, $0.0000 spent; total OpenAI spend $2.00
- 04:30 pilot gate: FAR(original)=0.95, TAR(original)=0.95, rewrite pass rate=1.0 -> PASSED
- 04:40 full run stopped again on a gpt-4o 429 (450k TPM) after 826/1132 gpt-4o verdicts; $10.34 spent. Fix: waits follow OpenAI's 'try again in Xs' hint, 15 tries, gpt-4o judge at 4 workers (per-judge workers key). Relaunched; cached verdicts are reused.
- 04:40 data: kept 145 of 174 pairs; dropped {'replayed reward differs': 13, 'task fixed later': 16}; wrote pairs.csv and label_audit_sheet.csv
- 04:40 pilot: 0 API calls, 160 answered from cache, $0.0000 spent; total OpenAI spend $10.34
- 04:40 pilot gate: FAR(original)=0.95, TAR(original)=0.95, rewrite pass rate=1.0 -> PASSED
- 04:49 full: 2391 API calls, 1005 answered from cache, $4.5866 spent; total OpenAI spend $14.93
- 04:51 fault judge on 20 successful runs: assigned a fault in 20/20 (authors {'agent': 20}); 80 API calls, 0 answered from cache, $0.0438 spent
- 04:51 analysis written to results/experiment/full
- 04:51 experiment finished
- 04:51-04:54 final report written at the top of this file (an earlier version of this line said 04:58; that was a guess)
- 04:54 read-only review of the outputs received; added confidence_check and a selectivity 'excludes 0' column; analysis rerun, no API calls
- 04:54 analysis written to results/experiment/full
- 05:41 check: all stages already finished (run_experiment exit=0 at 04:51, analysis rerun 04:54); nothing to resume, no calls made. caffeinate stopped.
- 10:31 study2 judges smoke: 40 API calls, 0 answered from cache, $0.3178 spent; Study 2 OpenAI spend $0.32
- 10:32 study2 failure types written
- 10:33 study2 manipulation check written (with blind rating)
- 10:39 study2 judges: 1090 API calls, 42 answered from cache, $7.1264 spent; Study 2 OpenAI spend $7.44
- 10:39 study2 analysis written to results/experiment/study2
- 13:23 study2 cue control: 565 API calls, 1 answered from cache, $3.6393 spent; Study 2 OpenAI spend $11.08
- 13:23 study2 analysis written to results/experiment/study2
