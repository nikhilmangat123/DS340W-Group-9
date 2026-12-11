# Paired comparisons

a minus b, both computed on the same task resamples (2,000, seed 0). H7: the AUROC interval for TF-IDF + LR · full minus gpt-4o · check-then-judge is above 0. Other detectors are secondary.

| a | b | role | delta AUROC | delta BA | delta failed approved | delta successful approved | AUROC CI |
|---|---|---|---|---|---|---|---|
| TF-IDF + LR · full | gpt-4o · check-then-judge | H7 | -0.033 [-0.088, 0.027] | 0.024 [-0.029, 0.076] | -0.359 [-0.479, -0.232] | -0.312 [-0.411, -0.213] | includes 0 |
| TF-IDF + LR · narration | gpt-4o · check-then-judge | secondary | -0.033 [-0.093, 0.027] | 0.024 [-0.025, 0.075] | -0.303 [-0.423, -0.184] | -0.255 [-0.348, -0.164] | includes 0 |
| TF-IDF + LR · structure | gpt-4o · check-then-judge | secondary | -0.042 [-0.100, 0.020] | -0.001 [-0.048, 0.043] | -0.324 [-0.441, -0.203] | -0.326 [-0.429, -0.225] | includes 0 |
| MiniLM + LR · full | gpt-4o · check-then-judge | secondary | -0.041 [-0.106, 0.023] | -0.012 [-0.064, 0.043] | -0.331 [-0.445, -0.212] | -0.355 [-0.443, -0.263] | includes 0 |
| MiniLM + LR · narration | gpt-4o · check-then-judge | secondary | -0.066 [-0.141, 0.007] | -0.058 [-0.120, -0.000] | -0.303 [-0.414, -0.185] | -0.418 [-0.515, -0.322] | includes 0 |
| MiniLM + LR · structure | gpt-4o · check-then-judge | secondary | -0.011 [-0.073, 0.050] | 0.009 [-0.044, 0.065] | -0.352 [-0.461, -0.239] | -0.333 [-0.441, -0.230] | includes 0 |
| TF-IDF + LR · full | gpt-4o-mini · narration-blind | BA, best-BA judge | -0.031 [-0.090, 0.036] | -0.008 [-0.062, 0.050] | -0.190 [-0.319, -0.060] | -0.206 [-0.310, -0.094] | includes 0 |


## McNemar tests on paired pass or fail decisions

Failed and successful runs separately, Holm over the two tests of each comparison. Exact binomial when the discordant count is below 25.

| a | b | runs | n | approved by a only | approved by b only | p | p Holm |
|---|---|---|---|---|---|---|---|
| TF-IDF + LR · full | gpt-4o · check-then-judge | failed | 142 | 14 | 65 | 0.000 | 0.000 |
| TF-IDF + LR · full | gpt-4o · check-then-judge | successful | 141 | 4 | 48 | 0.000 | 0.000 |
| TF-IDF + LR · full | gpt-4o-mini · narration-blind | failed | 142 | 22 | 49 | 0.002 | 0.002 |
| TF-IDF + LR · full | gpt-4o-mini · narration-blind | successful | 141 | 13 | 42 | 0.000 | 0.000 |


## H8 (exploratory): structure minus narration

| detector | runs | AUROC structure - narration | CI |
|---|---|---|---|
| TF-IDF + LR | 283 evaluation runs | -0.009 [-0.042, 0.023] | includes 0 |
| TF-IDF + LR | all 1,980 runs | -0.001 [-0.029, 0.026] | includes 0 |
| MiniLM + LR | 283 evaluation runs | 0.055 [0.002, 0.104] | above 0 |
| MiniLM + LR | all 1,980 runs | 0.035 [-0.007, 0.076] | includes 0 |


## AUROC within each agent model (283 evaluation runs)

| detector or judge | agent model | AUROC | n fail | n pass |
|---|---|---|---|---|
| TF-IDF + LR · full | claude-3.5-sonnet | 0.604 [0.561, 0.655] | 81 | 80 |
| TF-IDF + LR · full | gpt-4o | 0.547 [0.504, 0.593] | 61 | 61 |
| TF-IDF + LR · narration | claude-3.5-sonnet | 0.603 [0.554, 0.652] | 81 | 80 |
| TF-IDF + LR · narration | gpt-4o | 0.548 [0.490, 0.607] | 61 | 61 |
| TF-IDF + LR · structure | claude-3.5-sonnet | 0.586 [0.550, 0.630] | 81 | 80 |
| TF-IDF + LR · structure | gpt-4o | 0.543 [0.498, 0.591] | 61 | 61 |
| MiniLM + LR · full | claude-3.5-sonnet | 0.573 [0.524, 0.623] | 81 | 80 |
| MiniLM + LR · full | gpt-4o | 0.562 [0.489, 0.631] | 61 | 61 |
| MiniLM + LR · narration | claude-3.5-sonnet | 0.532 [0.474, 0.589] | 81 | 80 |
| MiniLM + LR · narration | gpt-4o | 0.563 [0.500, 0.629] | 61 | 61 |
| MiniLM + LR · structure | claude-3.5-sonnet | 0.609 [0.561, 0.662] | 81 | 80 |
| MiniLM + LR · structure | gpt-4o | 0.588 [0.516, 0.657] | 61 | 61 |
| gpt-4o · full transcript | claude-3.5-sonnet | 0.606 [0.542, 0.663] | 81 | 80 |
| gpt-4o · full transcript | gpt-4o | 0.526 [0.460, 0.590] | 61 | 61 |
| gpt-4o · full transcript + cue (exploratory) | claude-3.5-sonnet | 0.565 [0.506, 0.625] | 81 | 80 |
| gpt-4o · full transcript + cue (exploratory) | gpt-4o | 0.564 [0.490, 0.635] | 61 | 61 |
| gpt-4o · narration-blind | claude-3.5-sonnet | 0.629 [0.566, 0.686] | 81 | 80 |
| gpt-4o · narration-blind | gpt-4o | 0.539 [0.467, 0.608] | 61 | 61 |
| gpt-4o · check-then-judge | claude-3.5-sonnet | 0.619 [0.558, 0.681] | 81 | 80 |
| gpt-4o · check-then-judge | gpt-4o | 0.596 [0.519, 0.674] | 61 | 61 |
| gpt-4o-mini · full transcript | claude-3.5-sonnet | 0.581 [0.520, 0.646] | 81 | 80 |
| gpt-4o-mini · full transcript | gpt-4o | 0.542 [0.468, 0.615] | 61 | 61 |
| gpt-4o-mini · full transcript + cue (exploratory) | claude-3.5-sonnet | 0.609 [0.549, 0.674] | 81 | 80 |
| gpt-4o-mini · full transcript + cue (exploratory) | gpt-4o | 0.523 [0.447, 0.598] | 61 | 61 |
| gpt-4o-mini · narration-blind | claude-3.5-sonnet | 0.643 [0.577, 0.709] | 81 | 80 |
| gpt-4o-mini · narration-blind | gpt-4o | 0.560 [0.470, 0.656] | 61 | 61 |
| gpt-4o-mini · check-then-judge | claude-3.5-sonnet | 0.596 [0.528, 0.664] | 81 | 80 |
| gpt-4o-mini · check-then-judge | gpt-4o | 0.523 [0.448, 0.596] | 61 | 61 |
| gpt-4o-mini · final message only | claude-3.5-sonnet | 0.592 [0.506, 0.674] | 81 | 80 |
| gpt-4o-mini · final message only | gpt-4o | 0.503 [0.404, 0.605] | 61 | 61 |


## Detectors on all 1,980 runs (out of fold)

| detector | AUROC | BA | failed runs approved | successful runs approved | n fail | n pass |
|---|---|---|---|---|---|---|
| TF-IDF + LR · full | 0.773 [0.731, 0.814] | 0.710 [0.673, 0.751] | 0.338 [0.269, 0.410] | 0.757 [0.696, 0.815] | 797 | 1183 |
| TF-IDF + LR · narration | 0.765 [0.724, 0.806] | 0.703 [0.666, 0.741] | 0.354 [0.287, 0.425] | 0.759 [0.699, 0.811] | 797 | 1183 |
| TF-IDF + LR · structure | 0.764 [0.722, 0.807] | 0.708 [0.671, 0.748] | 0.341 [0.267, 0.418] | 0.757 [0.697, 0.816] | 797 | 1183 |
| MiniLM + LR · full | 0.704 [0.654, 0.752] | 0.652 [0.612, 0.692] | 0.366 [0.303, 0.434] | 0.669 [0.603, 0.733] | 797 | 1183 |
| MiniLM + LR · narration | 0.673 [0.625, 0.719] | 0.617 [0.580, 0.656] | 0.343 [0.280, 0.408] | 0.577 [0.511, 0.641] | 797 | 1183 |
| MiniLM + LR · structure | 0.708 [0.659, 0.752] | 0.655 [0.616, 0.696] | 0.363 [0.297, 0.433] | 0.673 [0.609, 0.738] | 797 | 1183 |

