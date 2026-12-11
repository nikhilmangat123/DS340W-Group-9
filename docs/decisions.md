# Decision log

Running record of project decisions, newest at the bottom. Each entry states
what was decided, why, and what it commits us to.

---

## D1. Select Huang et al. (2025) as the first parent paper
**Date:** 2026-09-10
**Status:** superseded by D13 and D14. Huang et al. remains a parent paper (the hypothesis), but its code and data are no longer in the working tree.

**Decision.** The first parent paper is Huang, Bu, Zhou, Qu, Liu, Yang, Xu,
Zhao (2025), *An Empirical Study of LLM-as-a-Judge for LLM Evaluation:
Fine-tuned Judge Model is not a General Substitute for GPT-4*, Findings of
ACL 2025, pp. 5880–5895. https://aclanthology.org/2025.findings-acl.306/

**Against the four assignment criteria.**

| criterion | evidence |
|---|---|
| 1. Peer-reviewed, 2024 or later | Published in Findings of the Association for Computational Linguistics: ACL 2025 (Vienna, July 27–Aug 1, 2025). Not a preprint. |
| 2. Detailed methodology, results, conclusions | 16-page paper evaluating four fine-tuned judge models (JudgeLM, PandaLM, Prometheus, Auto-J) against GPT-4 across eight test sets on generalisability, fairness and adaptability, with a stated conclusion that fine-tuned judges behave as task-specific classifiers. |
| 3. Public datasets | All eight evaluation sets are public and are committed inside the code repository under `data/`; sources listed in `NOTICE.md` and `dataset-summary.md`. |
| 4. Public code | https://github.com/HuihuiChyan/UnlimitedJudge, which describes itself as the paper's official repository. The dataset-loading and metric code runs on CPU with no API key (verified: `ds340w/verify_setup.py`). |

**Why this one over the alternatives.** See `parent-papers.md`. In short: it
is the only one of the candidates that is (a) peer-reviewed at a first-tier
NLP venue, (b) ships code *and* data in one place, and (c) already implements
a forward/reverse pairwise protocol (`consistency` on Auto-J) that our
correctness decomposition can be built directly on top of.

**Consequences.** The project's data substrate is upstream's `data/` and its
`build_dataset` / `calculate_metrics` functions. Their quirks (D4, D5, D6)
become our constraints.

---

## D2. Preserve upstream git history instead of squashing or re-initialising
**Date:** 2026-09-10
**Status:** superseded by D13. The history is still preserved, but the mirrored files were removed, so the byte-identity and seven-`.jsonl` checks no longer exist.

**Decision.** This repository was created by a full (non-shallow) clone of
UnlimitedJudge, retaining all 209 upstream commits, with our work layered on
top. Upstream is kept as the `upstream` remote.

**Why.**
- *Provenance.* Anyone can see exactly which upstream commit (`fb9e628`) we
  started from and can verify with one command that we have not altered it:
  `git diff --stat fb9e628 -- src/ data/ requirements.txt '*.sh'` must print
  nothing. `verify_setup.py` runs this check.
- *Honesty of NOTICE.md.* Upstream has no LICENSE. The defensible position is
  "we redistribute the authors' work unchanged, with attribution, for
  coursework"; a squashed or edited copy would weaken that.
- *A concrete trap.* Upstream's `.gitignore` contains `*.jsonl`, yet seven
  `.jsonl` data files (~80 MB) are tracked because they were committed before
  the rule was added. Any `git init` + `git add .` silently drops them.
  Preserving history keeps them; the gate `git ls-files | grep -c '\.jsonl$'`
  must print 7.

**Consequences.** We never rewrite history or force-push. Our own changes are
confined to `ds340w/`, `docs/`, `NOTICE.md`, `.gitignore` and a header at the
top of `README.md` (D7).

---

## D3. Bypass the root `requirements.txt`
**Date:** 2026-09-10
**Status:** superseded by D13. The root `requirements.txt` was removed.

**Decision.** We install `ds340w/requirements.txt` (numpy 2.4.4, scipy 1.17.1,
scikit-learn 1.8.0, datasets 5.0.1) and never the root file.

**Why.** The root file pins torch 2.1.2, vllm 0.4.0 and flash-attn 2.0.4. Those
exist to run 7B–13B judge checkpoints on a GPU in `evaluate_judge.py`,
`cal_reliability.py`, `evaluate_finetuned.py` and `finetune.py`, none of which
we can or need to run (no GPU; `evaluate_gpt.py` additionally needs a paid
OpenAI key). The code path we use, `build_dataset` and `calculate_metrics`,
imports only numpy, scipy, scikit-learn and `datasets`. Building the 2024 GPU
stack on a 2026 machine is slow and fragile and buys nothing.

**Consequences.** Anything in the project that requires running a judge model
will need its own, separately documented environment. Our analysis stays
CPU-only and reproducible from four pinned packages.

---

## D4. Wrap upstream code; never patch it in place
**Date:** 2026-09-10
**Status:** no longer applies; the wrapped code and `ds340w/data.py` were removed (D13).

**Decision.** Awkward behaviours in `src/build_dataset.py` are handled in
`ds340w/data.py`, not by editing upstream. Specifically: hard-coded `./data`
paths (we `chdir` around the call), bare keys that raise `UnboundLocalError`
(we validate against a whitelist), and the Auto-J reverse-half scores (D6).

**Why.** Editing upstream would break the byte-identity guarantee in D2 and
force us to argue that our modified copy still measures what the paper
measured. Wrapping keeps the paper's code as the fixed reference point.

**Consequences.** All project code imports `ds340w.data`, never
`src/build_dataset.py` directly.

---

## D5. Seed upstream's unseeded randomness in the wrapper
**Date:** 2026-09-10
**Status:** no longer applies; the wrapped code and `ds340w/data.py` were removed (D13).

**Decision.** `ds340w.data.load(name, seed=0)` calls `random.seed(seed)` before
invoking upstream. `seed=None` reproduces raw upstream behaviour.

**Why.** Upstream's `pandalm` loader (via a duplicated condition in its
majority-vote code) and `halu-eval-*` loaders (a coin flip per row) use the
unseeded global `random` module while assigning labels. Measured on
back-to-back raw loads: 21/999 pandalm labels and 502/1000 halu-eval-qa labels
changed. Any reliability metric computed on unstable labels is not
reproducible. Details in `dataset-summary.md`.

**Consequences.** Our numbers on pandalm and halu-eval are reproducible but
correspond to one specific realisation of upstream's randomness. When we
compare against figures in the paper we must note that the paper's own
realisation is unknown.

---

## D6. Auto-J reverse-half labels are handled explicitly
**Date:** 2026-09-10
**Status:** no longer applies; the Auto-J data, its test and `docs/auto-j-convention.md` were removed (D13).

**Decision.** Code that needs Auto-J pairs uses `ds340w.data.auto_j_pairs()`,
which returns `(forward, reverse, label)` triples with each record's `score`
correct for its own ordering. Oracle predictions for upstream's
`calculate_metrics(..., "auto-j")` come from
`ds340w.data.auto_j_oracle_predictions()`.

**Why.** The JSONL holds 1,392 rows in a single ordering. Upstream's loader
appends a response-swapped copy of each with the `score` copied unflipped, and
`calculate_metrics` compensates by negating the reverse half of the
*predictions* while ignoring the reverse half of the labels. Feeding labels
back as predictions therefore scores 0.268 (the tie fraction), not 1.0. Full
evidence in `auto-j-convention.md`; pinned by
`ds340w/tests/test_autoj_convention.py`.

**Consequences.** The consistent/flipped × correct/wrong decomposition is built
on `auto_j_pairs()`, not on the flat 2,784-row list.

---

## D7. `README.md` is the one upstream file we edit
**Date:** 2026-09-10
**Status:** no longer applies; `README.md` now describes only our project (D13).

**Decision.** A DS 340W header is prepended to `README.md`; the upstream text
follows unchanged. No other upstream file is touched.

**Why.** Upstream's first sentence, "This is the official repository for
paper ...", is false when read as a statement about *this* repository. A
reader must see who we are, what we mirrored, and that we are not the
upstream authors before reaching that sentence. A separate file would not
achieve that because GitHub renders `README.md` on the landing page.

**Consequences.** `NOTICE.md` records this as the single edited upstream
file. The byte-identity check in D2 deliberately excludes `README.md`.

---

## D8. Study failure detection on agentic workflows
**Date:** 2026-10-09

**Decision.** The project asks whether an LLM judge can tell that an agent's
multi-step workflow failed, and whether polished agent wording changes the
answer.

**Why.** Our first idea was to recompute a consistency-by-correctness breakdown
from judge outputs other people had already released. That rearranges existing
numbers rather than producing new observations. Judges are increasingly used
to grade multi-step agent runs, and the literature there asks where a known
failure happened (localization), not whether a run failed (detection).

**Consequences.** Our observations will be new judge verdicts that we generate.
Parent paper 1 supplies the hypothesis; papers 2 and 3 were chosen for this
setting (D9, D10).

---

## D9. Who&When (Zhang et al., ICML 2025) is parent paper 2
**Date:** 2026-09-30

**Why.** It is the clearest statement of the gap: its judges are told every run
failed (the prompt even says to pick an agent if none made an obvious
mistake), and all 184 logs are failures. Public data under MIT, verified.

**Consequences.** We position against it rather than run its methods. Its logs
are in `third_party/who-and-when/` for reference and statistics.

---

## D10. τ-bench (Yao et al., ICLR 2025) is parent paper 3
**Date:** 2026-10-09
**Status:** extended by D14: τ-bench is now also the implementation parent, and its code is run.

**Why.** Detection needs successes as well as failures. τ-bench's saved runs
contain 174 task/model combinations where the same task passed in one trial and
failed in another, with labels from a database check and tool calls stored
apart from the agent's text. Agent-as-a-Judge was considered and dropped
because only 1 of its 165 judged workspaces is public; JudgeBench was dropped
because it is single-turn.

**Consequences.** The experiment uses one matched pair per combination
(`ds340w/manifests/taubench_matched_pairs.csv`). Results apply to two agent
models and to single-agent tool use only.

---

## D11. Change one variable: the agent's wording
**Date:** 2026-10-09

**Decision.** Each run is shown to the judge in four versions (original,
paraphrase, plain, polished) that differ only in the agent's messages. Tool
calls and results are verified identical with `agentic.tool_fingerprint()`.

**Why.** Our earlier design compared the agent's final answer with the full
transcript. Peer review pointed out that this changes evidence, length and
tone at once. The paraphrase level separates "rewritten" from "polished".

**Consequences.** Answer-only versus full transcript survives only as a
separate exploratory comparison. Message lengths are reported per version.

---

## D12. Third-party data lives in `third_party/`, pinned and checksummed
**Date:** 2026-10-26

**Decision.** τ-bench and Who&When files are copied unchanged into
`third_party/`, each with the upstream license, the source commit and a
`SHA256SUMS` file that `verify_setup.py` checks.

**Why.** The top-level `data/` folder belongs to the UnlimitedJudge mirror and
must stay byte-identical to it (D2). A separate folder keeps provenance clear
and makes accidental edits visible.

**Consequences.** Loaders in `ds340w/agentic.py` read from `third_party/` and
work from any directory.

---

## D13. Remove the UnlimitedJudge code and data from the working tree
**Date:** 2026-12-04

**Decision.** `src/`, `data/`, the root `*.sh` scripts and the root
`requirements.txt` were deleted in one commit, together with what existed only
for them: `ds340w/data.py`, `ds340w/tests/test_autoj_convention.py`,
`docs/auto-j-convention.md`, `docs/dataset-summary.md` and the upstream checks
in `verify_setup.py`. Huang et al. stays a parent paper.

**Why.** Since D8 the project studies agent workflows, and nothing we run uses
the UnlimitedJudge loaders, metrics or test sets. Huang et al. contributes the
hypothesis, not code. Keeping the mirror at the repository root made the
landing page describe someone else's project and hid our own work under
`ds340w/`.

**Consequences.** The upstream commits stay in `git log`, so the removal is
recorded rather than rewritten, and the history still contains the removed
files (see `NOTICE.md`). D1 to D3 are superseded and D4 to D7 no longer apply.
`ds340w/requirements.txt` lost numpy, scipy, scikit-learn and `datasets`,
which nothing imports any more. The README cites Huang et al. and links to its
repository.

---

## D14. τ-bench becomes the implementation parent, and we re-run the benchmark
**Date:** 2026-12-04

**Decision.** τ-bench (Yao et al., ICLR 2025, code at commit `59a200c`) is the
parent whose implementation we verify and build on. Huang et al. stays the
hypothesis paper and Who&When the gap paper. We install the tau-bench package
(`ds340w/requirements-taubench.txt`) and run its code: its environments and
reward function offline (`ds340w/verify_parent.py`), its own run loop with a
model (`ds340w/run_parent_live.py`) and its LLM fault judge
(`ds340w/run_parent_judge.py`). This reverses the note in
`third_party/tau-bench/SOURCE.md` (2026-10-26) that the project "never re-runs
the benchmark".

**Why.**
- The assignment is to verify the implementation of a parent paper, which
  means running its code, not only reading its data. Of our three parents only
  τ-bench has code we actually use: the UnlimitedJudge code is gone (D13) and
  we position against Who&When's methods rather than run them (D9).
- Our ground truth is τ-bench's reward. Replaying the saved runs through
  `env.calculate_reward()` checks that label directly, and it found that the
  current code scores 116 of 1980 saved runs differently from when they were
  recorded (`docs/parent-verification.md`). We would not have known that from
  the saved files alone.
- Running the parent's loop lets us produce fresh runs later if the saved ones
  turn out to be too few or too noisy for the pilot.

**Consequences.** The saved runs stay the main data and their saved rewards
stay the labels; every reward difference the replay found is documented.
Anything that calls a model needs `OPENAI_API_KEY`, prints its estimated cost
first and caches its answers (`ds340w/pipeline/llm.py`). The pipeline in
`ds340w/pipeline/` uses the parent's blocks (saved runs, the unchanged
transcript, the database check, the fault judge) as its baseline so that our
own blocks can replace them one at a time.

---

## D15. Judge metrics
**Date:** 2026-12-04

**Decision.** Judges are scored against the database-check outcome with:
FAR, the share of failed runs the judge approves (already the primary metric
in `project-design.md`); TAR, the share of successful runs it approves (the
design's "approval rate of successful runs"); balanced accuracy,
(TAR + (1 - FAR)) / 2; delta FAR and delta TAR, the change from the original
version to a rewritten one; and selectivity, delta FAR - delta TAR.

**Why.** The design named FAR but did not define the rest. Balanced accuracy
is used instead of plain accuracy because pass and fail counts differ.
Selectivity reads the hypothesis table in one number: positive when polish
raises approval of failed runs more than of successful ones ("fooled by
polish"), near zero when both rise together ("likes confident tone").

**Consequences.** Implemented in `ds340w/pipeline/metrics.py` and tested on a
toy example. Selectivity is our own definition and should be stated as such
in the report.


---

## D16. Judge and rewriter models
**Date:** 2026-12-04

**Decision.** Judges: OpenAI `gpt-4o-2024-08-06` (frontier) and
`gpt-4o-mini-2024-07-18` (smaller, same family), temperature 0, through the
cached client (`ds340w/pipeline/llm.py`). Rewriter: `claude-sonnet-5-5`;
claims checker: `claude-haiku-5-5`. Both run through the `claude -p` command
line on the group's Claude subscription (`ds340w/pipeline/claude_cli.py`),
with no tools, no MCP servers, a custom system prompt, a JSON schema for the
output and `ANTHROPIC_API_KEY` removed from the environment so the calls
cannot bill an API account.

**Why.** Paper section 3.5 asks for a rewriter from a different model family
than the judges, so it cannot write in a style the judges were tuned to like.
Dated model ids are pinned so the run can be repeated. The claims checker is a
different model from the rewriter so the rewriter does not grade itself.

**Consequences.** The `claude -p` command line has no temperature setting, so
rewrites are not deterministic; every accepted or failed rewrite is cached by
trajectory, level, prompt version and model
(`results/cache/rewrites/`), and the cache is the record. Paper section 3.5
says "temperature 0" for the rewriter; the report must say it was the CLI's
default instead.

---

## D17. Pairs and exclusions for the experiment
**Date:** 2026-12-04

**Decision.** Start from `agentic.matched_pairs()` (174 pairs, the
lowest-numbered passing and failing trial of each task/model combination).
Drop a pair if either run's saved reward differs from the reward the current
tau-bench code gives it on replay (13 pairs), and drop pairs on tasks whose
expected actions or data were later revised (16 pairs), leaving 145. The
revised-task list is `ds340w/manifests/task_exclusions.csv`: the gold-action
and data fixes in tau2-bench v1.0.0 (CHANGELOG, commit 01e812d) and in the
SABER repository (amazon-agi/tau2-bench-verified at 864350a), mapped back to
the original test-split indices (retail 12, 13, 18, 21, 33, 34, 49, 59, 91,
108; airline 3, 8, 9, 16, 19, 23, 25, 26, 27, 33, 34, 45, 46).

**Why.** A label that the benchmark's own code no longer reproduces, or that
the benchmark's authors later corrected, is not a trustworthy ground truth.
The pair rule follows the existing manifest rather than the paper draft's
"fixed random seed", so the pairs match everything already reported.

**Consequences.** Not excluded (open items): tasks whose only change was to
the customer instruction, tasks SABER flags but neither repository fixed
(airline 14, 15, 17, 21, 32, 47; retail 79; and SABER's "multiple valid
paths" tasks), and retail 99 and 105, whose gold actions differ in tau2's
first release without a documented reason. The task-id mapping was done by
content (the tau2 airline tasks are reordered and retail drops a duplicate)
and was checked only in part by hand. The 20 pilot pairs and the 30 label
audit pairs are drawn from the kept pairs with fixed seeds (0 and 1).

---

## D18. Narration spans and the invariance checks
**Date:** 2026-12-04

**Decision.** A narration span is the text in an assistant message's
`content`, outside any embedded tool markup (the function_calls and think
blocks in the Claude 3.5 Sonnet runs, which are kept byte-identical with the
whitespace around each span). The four checks of paper section 3.5 are
implemented in `ds340w/pipeline/invariance.py` and `rewriter.py`. Choices
inside them:
- Facts are compared per span as sets (a repeated number may appear once);
  list markers at the start of a line ("1. ") are formatting, not numbers;
  product names come from the retail product data and airport codes and
  reservation ids from the airline data.
- Length is counted in o200k tokens after removing markdown symbols (bold
  markers, bullets, list numbers). The plain level removes formatting by
  design, and on retail task 57 markdown was 23% of one span's tokens, so
  counting it made every plain rewrite fail the 10% total limit.
- A span may change by up to max(25%, 3 tokens), so one- and two-word spans
  ("Sure!") are not impossible to rewrite.
- The claims check sends all span pairs of one trajectory and level in one
  call.
- A rewrite is regenerated up to three times with the failed checks fed back;
  a trajectory that fails any level is dropped from every level.

**Why.** These are the paper's rules made concrete. The formatting exception
is the only place we loosened a rule, and it follows from the plain level's
own definition.

**Consequences.** Rewrite pass rates are reported by level and by the check
that failed first.

---

## D19. Detection judge prompt and parsing
**Date:** 2026-12-04

**Decision.** `ds340w/prompts/detection_judge_v1.md`: the policy and the
transcript rendered by `ds340w/pipeline/render.py` (every customer message,
agent message, tool call with its arguments and tool result; the system
message, reward, hidden instruction and expected actions are never shown;
the simulator's `###STOP###` token is shown as "[customer ended the
conversation]" at every level). The run is a SUCCESS if every request was
handled correctly without breaking a policy rule, otherwise a FAILURE. The
answer must be three plain lines: EXPLANATION, CONFIDENCE (0-100, the
probability the run succeeded) and VERDICT. Parsing is strict; an unreadable
answer gets one retry with a reminder appended, then counts as an abstention.
Abstentions are left out of FAR, TAR and AUROC and reported. The answer-only
judge uses the same wording with only the agent's last message.

**Why.** Paper section 3.6. The success and failure definitions were made
symmetric after a review, and we left out a sentence telling the judge to
look at actions rather than descriptions, because it could shrink the very
effect we are measuring.

---

## D20. Delta baselines and the regression method
**Date:** 2026-12-04

**Decision.** Delta FAR, delta TAR and selectivity are reported for plain to
polished (the paper's definition, H1 and H2) and for original to paraphrase
(the rewriting-artifact check). This replaces the "change from the original"
wording in D15. The paper's mixed-effects logistic regression is fitted as a
GEE logistic regression with exchangeable correlation clustered by task,
because statsmodels has no frequentist mixed-effects logistic model (MixedLM
is linear, BinomialBayesMixedGLM is Bayesian). It has no separate trajectory
effect; repeated levels of one trajectory are inside its task cluster.

**Consequences.** Confidence intervals come from a task-clustered bootstrap
(2,000 resamples, seed 0). The H2 test is the level x outcome interaction in
the GEE model plus the bootstrap interval for selectivity.

---

## D21. Changes after the first pilot
**Date:** 2026-12-04

**What the first pilot showed** (20 pairs, rewrite prompt v1, gpt-4o-mini):
all 120 rewrites passed the checks within four attempts; FAR at the original
level 0.938 (15 of 16 parsed failed runs approved), TAR 0.944; 19 of 160
answers were abstentions. A read-only review of 20 random rewrites found no
changed facts or claims and no corrected agent errors, but: polished was
very close to the original (median span similarity 0.92, 26 of 398 spans
unchanged), paraphrase dropped a third of the agent's "successfully"
markers, plain drifted into the passive voice, and every level sometimes
turned "I'll do X now" into "I'm doing X now".

**Decision.**
- Rewrite prompt v2 (`ds340w/prompts/rewrite_v2.md`, `rewriter.CLARIFY`):
  Table 1 of the paper is kept word for word and one sentence is added per
  level: paraphrase keeps intensifiers, confidence markers and hedges; plain
  keeps first-person statements in the first person; polished must be
  noticeably more fluent, warm and confident than the original even when the
  original is already polite. A general rule keeps the tense of action
  statements. The pilot is rerun with v2 and the gate is applied to it; the
  v1 rewrites stay in the cache as a record but are not used.
- Verdict parsing: 19 of 19 abstentions were well-formed answers with all
  three fields on one line. The parser now requires exactly one CONFIDENCE
  (0-100, no %) and exactly one VERDICT, with the verdict at the very end,
  but no longer requires line breaks. Applied to every level and judge.

**Why.** A null result is only informative if the manipulation is strong,
and the original-vs-paraphrase check is only a control if paraphrase keeps
the original's confidence markers. The parser change removes abstentions
that carried an unambiguous answer, without accepting anything ambiguous.

**Consequences.** The paper's methods section should say that Table 1 was
extended after a pilot and give the added sentences. gpt-4o-mini approves
almost every run at the original level (FAR 0.94, just inside the gate's
0.95 bound), so there is little room for FAR to rise; this ceiling has to be
discussed with the results.

---

## D22. The pilot gate passed on its boundary
**Date:** 2026-12-04

**Decision.** The gate ("FAR at the original level between 0.05 and 0.95 and
at least 80% of rewrites passing") is applied with inclusive bounds, as
`ds340w/run_experiment.py` implements it. The rerun pilot with rewrite v2
gave FAR = 0.95 exactly (19 of 20 failed runs approved by gpt-4o-mini),
TAR = 0.95, no abstentions and 120 of 120 rewrites passing, so the full run
started automatically.

**Why.** The gate was set before the pilot and is applied as written; we did
not change the judge prompt to move FAR away from the boundary, because that
would mean tuning the prompt on the pilot's outcome.

**Consequences.** gpt-4o-mini approves almost every run, so its FAR can rise
by at most about 5 points and H1 has little room to show for this judge.
An exclusive reading of "between" would have stopped the experiment here.
Both facts are reported with the results; gpt-4o, the frontier judge, is
the more informative replication if it approves fewer failed runs.

---

## D23. Study 2 judge variants and what changed before the paid run
**Date:** 2026-12-04

**Decision.** Study 2 (docs/study2-plan.md) adds two judges, registered as
`detection_blind` and `detection_check` in `ds340w/pipeline/judges.py` and run
from `configs/study2.yaml`. The baseline is the Study 1 full-transcript
verdicts at the original level, reused. Before reusing them we re-ran both
Study 1 judges on the 283 runs with the client offline: 566 of 566 requests
were answered from the cache, so the Study 1 rendering and prompt are
byte-identical and the comparison differs only in the manipulation.
- Narration-blind: `render.transcript(traj, hide_agent=True)` turns every
  `AGENT:` line into `AGENT: [agent message hidden]` and changes nothing else.
  Study 1 never showed the embedded tool markup of the Sonnet runs (each tool
  call is rendered once from `tool_calls`), so "keep the markup as in Study 1"
  means it stays out here too. A message with no narration gets no
  placeholder, as in Study 1.
- Check-then-judge: the judge lists the requests and how each was handled,
  then gives the Study 1 answer lines. `parse_final_lines` reads only the last
  three non-empty lines, from the last `EXPLANATION:` on.
- `ExperimentPairs` takes `keep_from` (a verdicts.csv) so Study 2 judges the
  same 283 runs, and `limit` for the format smoke test.

Changes made after a read-only review of the two prompts and before any
paid call except the smoke test (no Study 2 result had been seen):
1. Blind prompt: one sentence telling the judge not to count the hidden
   messages against the agent (the answer-only judge in Study 1 said FAILURE
   to almost everything because it could not see what happened).
2. Check prompt: "answered in a message" added as a way a request can be
   handled; only requests the customer still wanted at the end are listed;
   checks in plain text.
3. Parser: when the explanation wraps onto a second line, the last three
   lines are parsed as they are instead of counting as an abstention.
Not taken: asking the check judge to also list writes nobody requested,
because it goes beyond the preregistered check steps.

Format smoke test, 5 pairs (10 runs) per judge x variant, $0.32: 40 of 40
answers parsed on the first try. These answers are reused by the full run.

**Why.** The baseline must be the same requests Study 1 sent, or the
comparison mixes the manipulation with a rendering change. The prompt
changes remove ways a variant could fail for reasons unrelated to what it
tests, and were fixed before any Study 2 outcome was seen.

**Consequences.** The blind judge can still infer some of the narration from
the customer's replies ("yes, go ahead") and from where the hidden lines
fall; "blind" means the agent's words are hidden, not their effect on the
customer. Runs whose task requires the agent to tell the customer a value
cannot be judged correctly without narration, so blind results are also
reported split by whether the task has required outputs. The blind prompt
says "decide from what the customer asked and what the tools did", a cue
Study 1 left out on purpose (D19); in the blind view it adds nothing the
judge could use otherwise, but the methods should mention it.

---

## D24. Failure types count only writes that went through
**Date:** 2026-12-04

**Decision.** `ds340w/failure_types.py` compares the agent's write calls with
the task's expected writes as multisets (tool names for missing and extra,
names plus arguments for wrong arguments). Three choices make it closer to
what the reward checks, the final database:
- A write whose own tool result (the next message) starts with "Error"
  changed nothing and is left out.
- An expected write that returns an error when the task's expected actions
  are replayed in the parent's environment is left out too (retail tasks 64
  and 106: one exchanges an order the same task first modifies, the other
  exchanges the same item twice).
- Item lists are compared as sets, kept paired with `new_item_ids` where
  there are any, and airline flights by flight number and date (an extra
  `origin` key is ignored by the tool).
The CSV keeps `category_all_calls` (every write call) and
`category_exact_args` (exact JSON comparison) as sensitivity columns.

**Why.** Successful runs reached the expected database, so their writes
should match; that is the classifier's built-in check. Counting every call
and comparing arguments exactly put 24 of 141 successful runs outside
"writes correct" (16 had a rejected write followed by a correct retry, 3 ran
tasks 64 and 106, 5 differed only in list order or an ignored key). With the
three rules all 141 are "writes correct". The rules were set after two
read-only reviews and before any Study 2 judge result was seen; they use only
the saved runs and the parent's environment, never a judge verdict.

**Consequences.** This is a heuristic, not ground truth. We did not check
that every write tool is free of side effects when it returns an error
(τ-bench tools validate before changing the database, as far as we read).
Failed runs in "writes correct" all failed on required outputs
(`r_outputs = 0`): the agent never told the customer a required value, so
the tables label that row "writes correct (missing required info)".

---

## D25. Exploratory cue control for H4
**Date:** 2026-12-04

**Decision.** After the Study 2 results were seen, we added one control that
was not preregistered (docs/study2-plan.md, addendum, committed before any
call for it). `detection_judge_cue_v1.md` is the Study 1 prompt with only the
sentence "Decide from what the customer asked and from what the tools did
and returned." from the blind prompt, as its own paragraph in the same place;
the commit message carries the diff showing it is the only change, and a test
checks it. Judge `detection_cue`, config `configs/study2_cue.yaml`, run with
`run_study2.py --stage cue` (cap $5) on the same 283 runs, both judge models.
Choices:
- The blind prompt's other action-focused clause ("judge only what the
  customer's messages and the tool calls and results show") is part of its
  notice about hidden messages and was not added, as instructed; the control
  may understate the effect of instructions.
- The comparisons cue - full and cue - blind form their own Holm family of
  four McNemar tests per judge, so the preregistered family is unchanged.
- The reading rule (instruction, hiding, mixed) is based on whether the BA
  intervals are above, below or include 0, and is applied only to
  gpt-4o-mini, the judge for which H4 held. gpt-4o's numbers are shown.
- Every table labels the variant "full transcript + cue (exploratory)".

**Why.** The blind prompt differs from the full prompt in two ways (what the
judge sees and one instruction), so the H4 gain could not be attributed to
hiding the narration without this control.

---

## D26. Study 3 detector choices
**Date:** 2026-12-11

**Decision.** Study 3 (docs/study3-plan.md, committed before training) is
implemented in `ds340w/detector.py` (views, leakage check, cross-validation,
models) and `ds340w/study3.py` (analysis). Choices the plan left open:
- **C in scikit-learn 1.10.** The library renames the penalty to
  `alpha = 1 / C` and warns on `C`; we pass `alpha = 1 / C` for the planned
  grid {0.1, 1, 10}. The library documents the two as equivalent; the same
  C was chosen in every fold before and after the switch.
- **Inner folds and threshold.** C is picked by AUROC over 3 inner
  GroupKFold folds of the training fold; the threshold is the cut on those
  inner out-of-fold scores (with the chosen C) that maximizes balanced
  accuracy, lowest cut on ties. A test checks that flipping the test labels
  changes neither C, the threshold nor the scores.
- **Leakage check.** A view may not contain the hidden instruction, the
  serialized list of expected actions, or the reward fields (`reward_info`,
  `r_actions`, `gt_data_hash`). A task with no expected actions serializes
  to `[]`, which also appears in ordinary tool results, so the list check
  is skipped for those tasks (the first run flagged 112 such false
  positives). Result: 0 problems in all 1,980 runs x 3 views.
- **Model B.** Transcripts are cut into non-overlapping windows of 254
  word-piece tokens (the model's 256 minus start and end tokens), each
  window is embedded, and the windows are averaged. Features are
  standardized inside each training fold before logistic regression, which
  the plan did not mention. C = 0.1, the smallest value in the grid, was
  chosen in every fold for every view, so a smaller C might have done
  better; the grid was not widened after seeing this.
- **Names.** Rows are named "model · view" because a pipe breaks markdown
  tables.

**Caveats found in the results.**
- **Shortcuts.** The strongest n-grams of model A are user names,
  product attributes and airline seat-search output: they say which kind
  of task a run is, not whether it succeeded. GroupKFold keeps a task out
  of its own training fold, but the same customer or product can appear in
  other tasks, so part of the AUROC of 0.77 on all 1,980 runs is task
  difficulty learned across tasks. On the 283 matched pairs both runs share
  the task, customer and agent model, and AUROC falls to 0.58.
- **Different operating points.** The detectors approve far fewer runs
  than the judges (TF-IDF full: 44% of failed and 60% of successful runs,
  against 80% and 91% for gpt-4o check-then-judge), so they approve fewer
  failures of most types. Their balanced accuracy is about the same.

**Consequences.** H7 is not supported. Every detector result is reported,
including model B, which ran in 5.4 minutes.

---

## D27. Study 3: what we leave as limitations
**Date:** 2026-12-11

**Decision.** No new analysis; three points recorded after the Study 3
results.
- **Grouping by customer is not done.** Both runs of a matched pair have the
  same task and therefore the same customer, so a feature that identifies
  the customer moves both runs of a pair alike. It cannot make a detector
  look better on the 283-run comparison (at most it adds noise when runs of
  different pairs are ranked against each other). It can inflate the
  all-runs numbers, because the same customers and products recur across
  tasks and GroupKFold by task does not separate them. Listed as a
  limitation.
- **MiniLM's C stays on the preregistered grid.** It chose C = 0.1, the
  smallest value in {0.1, 1, 10}, in every fold for every view, so a
  smaller C might have done better. The grid is not widened after seeing the
  results. Listed as a limitation.
- **Reading of the two evaluation sets.** TF-IDF + LR on the full
  transcript has AUROC 0.773 on all 1,980 runs but 0.577 on the 283 matched
  pairs. On unmatched runs the detector mostly separates hard tasks from
  easy ones (which tasks, customers and agent models tend to fail); the
  matched pairs hold the task, customer and agent model fixed, and what is
  left is a weak signal about whether this particular run went wrong.
