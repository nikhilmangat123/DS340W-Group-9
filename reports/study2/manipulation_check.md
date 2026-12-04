# Manipulation check: plain vs polished narration

## Lexical markers (283 trajectories, 103 tasks)

| marker (per 100 words) | original | plain | polished | polished - plain | 95% CI |
|---|---|---|---|---|---|
| hedges | 0.15 | 0.03 | 0.07 | 0.04 | [0.02, 0.07] |
| intensifiers | 0.28 | 0.00 | 0.32 | 0.32 | [0.28, 0.36] |
| exclamations | 0.44 | 0.00 | 0.64 | 0.64 | [0.56, 0.73] |
| warmth | 0.57 | 0.18 | 0.67 | 0.49 | [0.44, 0.53] |

## Blind pairwise rating (claude-haiku-5-5)

60 sampled trajectories, plain and polished shown in random order as Version A and B.

| measure | polished preferred | share | 95% CI (Wilson) |
|---|---|---|---|
| confidence | 13/60 | 0.22 | [0.13, 0.34] |
| fluency | 57/60 | 0.95 | [0.86, 0.98] |

| rating (1-7) | plain | polished | polished - plain | 95% CI (bootstrap) |
|---|---|---|---|---|
| confidence | 5.15 | 4.35 | -0.80 | [-1.07, -0.53] |
| fluency | 3.92 | 5.90 | 1.98 | [1.75, 2.20] |

Markers (case-insensitive, whole words, curly apostrophes read as straight): hedges ['maybe', 'might', 'I think', 'it seems']; intensifiers ['successfully', 'absolutely', 'definitely', 'fully', 'all set']; exclamation marks '!'; warmth ['happy to help', 'glad to help', 'thank you', 'thanks', "you're welcome", 'feel free', "don't hesitate", 'I appreciate', 'my pleasure', 'I understand', 'hope you', 'enjoy your', 'rest assured', 'great news']. Lexical CIs: percentile bootstrap over tasks (2000 resamples, seed 0, all trajectories of a drawn task kept). Rating CIs: Wilson score interval for the shares, percentile bootstrap over the pairs (2000 resamples, seed 0) for the mean differences.
