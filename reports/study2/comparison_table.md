# Study 2: judge variants (283 runs, original level)

95% task-clustered bootstrap intervals, 2,000 resamples, seed 0. Full transcript and final message only are the Study 1 verdicts, reused. Full transcript + cue is an exploratory control added after the Study 2 results (plan addendum), not preregistered.

| judge model | variant | FAR | TAR | BA | AUROC | n fail | n pass | abstentions |
|---|---|---|---|---|---|---|---|---|
| gpt-4o | full transcript | 0.648 [0.557, 0.737] | 0.794 [0.715, 0.867] | 0.573 [0.529, 0.615] | 0.571 [0.527, 0.616] | 142 | 141 | 0 |
| gpt-4o | full transcript + cue (exploratory) | 0.648 [0.563, 0.732] | 0.794 [0.717, 0.867] | 0.573 [0.533, 0.614] | 0.564 [0.518, 0.612] | 142 | 141 | 0 |
| gpt-4o | narration-blind | 0.725 [0.639, 0.807] | 0.865 [0.803, 0.922] | 0.570 [0.530, 0.611] | 0.592 [0.544, 0.640] | 142 | 141 | 0 |
| gpt-4o | check-then-judge | 0.803 [0.730, 0.870] | 0.908 [0.851, 0.957] | 0.552 [0.518, 0.588] | 0.610 [0.556, 0.664] | 142 | 141 | 0 |
| gpt-4o-mini | full transcript | 0.810 [0.741, 0.874] | 0.858 [0.793, 0.919] | 0.524 [0.483, 0.566] | 0.564 [0.509, 0.616] | 142 | 141 | 0 |
| gpt-4o-mini | full transcript + cue (exploratory) | 0.775 [0.704, 0.842] | 0.887 [0.831, 0.936] | 0.556 [0.517, 0.596] | 0.573 [0.520, 0.625] | 142 | 141 | 0 |
| gpt-4o-mini | narration-blind | 0.634 [0.547, 0.716] | 0.801 [0.730, 0.869] | 0.584 [0.533, 0.631] | 0.608 [0.543, 0.665] | 142 | 141 | 0 |
| gpt-4o-mini | check-then-judge | 0.754 [0.674, 0.828] | 0.879 [0.810, 0.938] | 0.563 [0.515, 0.613] | 0.565 [0.512, 0.621] | 142 | 141 | 0 |
| gpt-4o-mini | final message only | 0.056 [0.021, 0.099] | 0.057 [0.021, 0.101] | 0.500 [0.475, 0.527] | 0.548 [0.483, 0.610] | 142 | 141 | 0 |
