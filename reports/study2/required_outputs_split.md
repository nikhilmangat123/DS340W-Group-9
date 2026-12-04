# Exploratory: tasks with and without required outputs

A task with required outputs passes only if the agent tells the customer a value, which the narration-blind judge cannot see.

| judge model | required outputs | variant | FAR | TAR | BA | n fail | n pass |
|---|---|---|---|---|---|---|---|
| gpt-4o | no | full transcript | 0.628 [0.528, 0.724] | 0.783 [0.696, 0.864] | 0.578 [0.534, 0.625] | 121 | 120 |
| gpt-4o | yes | full transcript | 0.762 [0.550, 0.952] | 0.857 [0.682, 1.000] | 0.548 [0.420, 0.678] | 21 | 21 |
| gpt-4o | no | full transcript + cue (exploratory) | 0.628 [0.529, 0.723] | 0.783 [0.696, 0.866] | 0.578 [0.536, 0.620] | 121 | 120 |
| gpt-4o | yes | full transcript + cue (exploratory) | 0.762 [0.545, 0.952] | 0.857 [0.682, 1.000] | 0.548 [0.401, 0.688] | 21 | 21 |
| gpt-4o | no | narration-blind | 0.711 [0.612, 0.803] | 0.858 [0.792, 0.923] | 0.574 [0.531, 0.617] | 121 | 120 |
| gpt-4o | yes | narration-blind | 0.810 [0.647, 0.952] | 0.905 [0.773, 1.000] | 0.548 [0.457, 0.638] | 21 | 21 |
| gpt-4o | no | check-then-judge | 0.810 [0.732, 0.878] | 0.900 [0.837, 0.958] | 0.545 [0.507, 0.583] | 121 | 120 |
| gpt-4o | yes | check-then-judge | 0.762 [0.545, 0.952] | 0.952 [0.842, 1.000] | 0.595 [0.500, 0.700] | 21 | 21 |
| gpt-4o-mini | no | full transcript | 0.802 [0.723, 0.872] | 0.858 [0.785, 0.922] | 0.528 [0.484, 0.576] | 121 | 120 |
| gpt-4o-mini | yes | full transcript | 0.857 [0.700, 1.000] | 0.857 [0.684, 1.000] | 0.500 [0.429, 0.564] | 21 | 21 |
| gpt-4o-mini | no | full transcript + cue (exploratory) | 0.760 [0.681, 0.831] | 0.883 [0.824, 0.939] | 0.562 [0.520, 0.606] | 121 | 120 |
| gpt-4o-mini | yes | full transcript + cue (exploratory) | 0.857 [0.652, 1.000] | 0.905 [0.762, 1.000] | 0.524 [0.428, 0.630] | 21 | 21 |
| gpt-4o-mini | no | narration-blind | 0.636 [0.545, 0.721] | 0.792 [0.711, 0.869] | 0.578 [0.526, 0.630] | 121 | 120 |
| gpt-4o-mini | yes | narration-blind | 0.619 [0.409, 0.842] | 0.857 [0.652, 1.000] | 0.619 [0.475, 0.763] | 21 | 21 |
| gpt-4o-mini | no | check-then-judge | 0.744 [0.661, 0.824] | 0.875 [0.798, 0.942] | 0.566 [0.516, 0.618] | 121 | 120 |
| gpt-4o-mini | yes | check-then-judge | 0.810 [0.591, 1.000] | 0.905 [0.762, 1.000] | 0.548 [0.444, 0.655] | 21 | 21 |
| gpt-4o-mini | no | final message only | 0.066 [0.024, 0.119] | 0.067 [0.024, 0.118] | 0.500 [0.472, 0.531] | 121 | 120 |
| gpt-4o-mini | yes | final message only | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | 21 | 21 |
