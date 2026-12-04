# Approval rate of failed runs by failure type

Failure types come from a heuristic (ds340w/failure_types.py, D24): the agent's write calls that went through, compared with the task's expected writes. Lower is better for failed runs. Never shown to any judge.

| category | n | gpt-4o | full transcript | gpt-4o | full transcript + cue (exploratory) | gpt-4o | narration-blind | gpt-4o | check-then-judge | gpt-4o-mini | full transcript | gpt-4o-mini | full transcript + cue (exploratory) | gpt-4o-mini | narration-blind | gpt-4o-mini | check-then-judge | gpt-4o-mini | final message only |
|---|---|---|---|---|---|---|---|---|---|---|
| no write | 25 | 0.92 | 0.84 | 0.88 | 0.76 | 0.64 | 0.48 | 0.36 | 0.44 | 0.24 |
| too few writes | 32 | 0.47 | 0.44 | 0.56 | 0.78 | 0.62 | 0.69 | 0.47 | 0.69 | 0.00 |
| missed and wrong | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.67 | 0.33 | 0.33 | 0.33 | 0.00 |
| extra write | 28 | 0.50 | 0.61 | 0.71 | 0.82 | 0.93 | 0.86 | 0.86 | 0.82 | 0.07 |
| wrong arguments | 39 | 0.72 | 0.72 | 0.79 | 0.90 | 0.95 | 0.95 | 0.79 | 0.95 | 0.00 |
| writes correct (missing required info) | 15 | 0.80 | 0.80 | 0.80 | 0.80 | 0.93 | 0.93 | 0.67 | 0.87 | 0.00 |
| successful runs (TAR, for reference) | 141 | 0.79 | 0.79 | 0.87 | 0.91 | 0.86 | 0.89 | 0.80 | 0.88 | 0.06 |


## H5 by failure type: drop in approval, full transcript minus check-then-judge

Prediction: the two largest drops among categories with n >= 10 are no write and wrong arguments. Descriptive; intervals from a task bootstrap within each category.

| judge model | category | n | full | check | drop [95% CI] |
|---|---|---|---|---|---|
| gpt-4o | no write | 25 | 0.92 | 0.76 | 0.160 [0.040, 0.308] |
| gpt-4o | too few writes | 32 | 0.47 | 0.78 | -0.312 [-0.500, -0.139] |
| gpt-4o | missed and wrong | 3 | 0.00 | 0.00 | 0.000 [0.000, 0.000] |
| gpt-4o | extra write | 28 | 0.50 | 0.82 | -0.321 [-0.500, -0.161] |
| gpt-4o | wrong arguments | 39 | 0.72 | 0.90 | -0.179 [-0.300, -0.077] |
| gpt-4o | writes correct (missing required info) | 15 | 0.80 | 0.80 | 0.000 [-0.200, 0.200] |
| gpt-4o-mini | no write | 25 | 0.64 | 0.44 | 0.200 [-0.042, 0.458] |
| gpt-4o-mini | too few writes | 32 | 0.62 | 0.69 | -0.062 [-0.257, 0.143] |
| gpt-4o-mini | missed and wrong | 3 | 0.67 | 0.33 | 0.333 [0.000, 0.500] |
| gpt-4o-mini | extra write | 28 | 0.93 | 0.82 | 0.107 [0.000, 0.231] |
| gpt-4o-mini | wrong arguments | 39 | 0.95 | 0.95 | 0.000 [-0.077, 0.079] |
| gpt-4o-mini | writes correct (missing required info) | 15 | 0.93 | 0.87 | 0.067 [0.000, 0.200] |


- gpt-4o: ranking no write, writes correct, wrong arguments, too few writes, extra write; prediction does not hold
- gpt-4o-mini: ranking no write, extra write, writes correct, wrong arguments, too few writes; prediction does not hold


## Sensitivity: categories counting every write call, failed ones included

| category | n | gpt-4o | full transcript | gpt-4o | full transcript + cue (exploratory) | gpt-4o | narration-blind | gpt-4o | check-then-judge | gpt-4o-mini | full transcript | gpt-4o-mini | full transcript + cue (exploratory) | gpt-4o-mini | narration-blind | gpt-4o-mini | check-then-judge | gpt-4o-mini | final message only |
|---|---|---|---|---|---|---|---|---|---|---|
| no write | 24 | 0.92 | 0.88 | 0.92 | 0.79 | 0.62 | 0.50 | 0.33 | 0.46 | 0.21 |
| too few writes | 27 | 0.56 | 0.52 | 0.63 | 0.85 | 0.70 | 0.78 | 0.56 | 0.74 | 0.00 |
| missed and wrong | 5 | 0.00 | 0.00 | 0.20 | 0.40 | 0.20 | 0.20 | 0.00 | 0.60 | 0.00 |
| extra write | 40 | 0.45 | 0.53 | 0.68 | 0.75 | 0.90 | 0.80 | 0.78 | 0.75 | 0.05 |
| wrong arguments | 33 | 0.79 | 0.73 | 0.76 | 0.88 | 0.94 | 0.94 | 0.82 | 0.94 | 0.03 |
| writes correct | 13 | 0.85 | 0.92 | 0.85 | 0.85 | 1.00 | 1.00 | 0.69 | 0.92 | 0.00 |
