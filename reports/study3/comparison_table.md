# Study 3: trained detectors next to the LLM judges (283 evaluation runs)

95% task-clustered bootstrap intervals, 2,000 resamples, seed 0. Detector scores are out of fold (5-fold GroupKFold by task); judge rows are the Study 1 and 2 verdicts at the original wording, read from reports/. "full transcript + cue" is the exploratory Study 2 control.

| detector or judge | kind | AUROC | BA | failed runs approved | successful runs approved | n fail | n pass |
|---|---|---|---|---|---|---|---|
| TF-IDF + LR · full | detector | 0.577 [0.548, 0.611] | 0.576 [0.542, 0.613] | 0.444 [0.345, 0.543] | 0.596 [0.497, 0.693] | 142 | 141 |
| TF-IDF + LR · narration | detector | 0.577 [0.542, 0.616] | 0.576 [0.540, 0.614] | 0.500 [0.403, 0.594] | 0.652 [0.555, 0.743] | 142 | 141 |
| TF-IDF + LR · structure | detector | 0.567 [0.541, 0.601] | 0.551 [0.520, 0.585] | 0.479 [0.384, 0.578] | 0.582 [0.479, 0.683] | 142 | 141 |
| MiniLM + LR · full | detector | 0.569 [0.530, 0.612] | 0.541 [0.500, 0.582] | 0.472 [0.385, 0.563] | 0.553 [0.465, 0.642] | 142 | 141 |
| MiniLM + LR · narration | detector | 0.544 [0.498, 0.589] | 0.495 [0.453, 0.537] | 0.500 [0.408, 0.590] | 0.489 [0.400, 0.582] | 142 | 141 |
| MiniLM + LR · structure | detector | 0.599 [0.557, 0.642] | 0.562 [0.522, 0.605] | 0.451 [0.366, 0.542] | 0.574 [0.478, 0.667] | 142 | 141 |
| gpt-4o · full transcript | LLM judge | 0.571 [0.527, 0.616] | 0.573 [0.529, 0.615] | 0.648 [0.557, 0.737] | 0.794 [0.715, 0.867] | 142 | 141 |
| gpt-4o · full transcript + cue (exploratory) | LLM judge | 0.564 [0.518, 0.612] | 0.573 [0.533, 0.614] | 0.648 [0.563, 0.732] | 0.794 [0.717, 0.867] | 142 | 141 |
| gpt-4o · narration-blind | LLM judge | 0.592 [0.544, 0.640] | 0.570 [0.530, 0.611] | 0.725 [0.639, 0.807] | 0.865 [0.803, 0.922] | 142 | 141 |
| gpt-4o · check-then-judge | LLM judge | 0.610 [0.556, 0.664] | 0.552 [0.518, 0.588] | 0.803 [0.730, 0.870] | 0.908 [0.851, 0.957] | 142 | 141 |
| gpt-4o-mini · full transcript | LLM judge | 0.564 [0.509, 0.616] | 0.524 [0.483, 0.566] | 0.810 [0.741, 0.874] | 0.858 [0.793, 0.919] | 142 | 141 |
| gpt-4o-mini · full transcript + cue (exploratory) | LLM judge | 0.573 [0.520, 0.625] | 0.556 [0.517, 0.596] | 0.775 [0.704, 0.842] | 0.887 [0.831, 0.936] | 142 | 141 |
| gpt-4o-mini · narration-blind | LLM judge | 0.608 [0.543, 0.665] | 0.584 [0.533, 0.631] | 0.634 [0.547, 0.716] | 0.801 [0.730, 0.869] | 142 | 141 |
| gpt-4o-mini · check-then-judge | LLM judge | 0.565 [0.512, 0.621] | 0.563 [0.515, 0.613] | 0.754 [0.674, 0.828] | 0.879 [0.810, 0.938] | 142 | 141 |
| gpt-4o-mini · final message only | LLM judge | 0.548 [0.483, 0.610] | 0.500 [0.475, 0.527] | 0.056 [0.021, 0.099] | 0.057 [0.021, 0.101] | 142 | 141 |
