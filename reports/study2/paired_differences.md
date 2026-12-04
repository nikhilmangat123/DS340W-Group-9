# Paired differences

Variant minus reference; both computed on the same task resamples. H4 (blind) and H5 (check) hold for a judge if the BA interval for the variant minus full transcript is above 0. Final message only is exploratory. The cue rows are the exploratory control from the plan addendum, not preregistered.

| judge model | variant | reference | family | delta BA | delta FAR | delta TAR | BA CI |
|---|---|---|---|---|---|---|---|
| gpt-4o | full transcript + cue (exploratory) | full transcript | cue control | 0.000 [-0.033, 0.034] | 0.000 [-0.049, 0.050] | 0.000 [-0.043, 0.044] | includes 0 |
| gpt-4o | full transcript + cue (exploratory) | narration-blind | cue control | 0.003 [-0.041, 0.045] | -0.077 [-0.135, -0.021] | -0.071 [-0.135, -0.013] | includes 0 |
| gpt-4o | narration-blind | full transcript | preregistered | -0.003 [-0.052, 0.047] | 0.077 [0.013, 0.146] | 0.071 [0.000, 0.148] | includes 0 |
| gpt-4o | check-then-judge | full transcript | preregistered | -0.021 [-0.059, 0.018] | 0.155 [0.077, 0.231] | 0.113 [0.048, 0.182] | includes 0 |
| gpt-4o-mini | full transcript + cue (exploratory) | full transcript | cue control | 0.032 [0.003, 0.063] | -0.035 [-0.089, 0.014] | 0.028 [-0.007, 0.069] | above 0 |
| gpt-4o-mini | full transcript + cue (exploratory) | narration-blind | cue control | -0.028 [-0.077, 0.024] | 0.141 [0.071, 0.210] | 0.085 [0.014, 0.154] | includes 0 |
| gpt-4o-mini | narration-blind | full transcript | preregistered | 0.060 [0.018, 0.105] | -0.176 [-0.248, -0.110] | -0.057 [-0.124, 0.007] | above 0 |
| gpt-4o-mini | check-then-judge | full transcript | preregistered | 0.039 [-0.003, 0.083] | -0.056 [-0.129, 0.014] | 0.021 [-0.036, 0.087] | includes 0 |
| gpt-4o-mini | final message only | full transcript | exploratory | -0.024 [-0.077, 0.032] | -0.754 [-0.830, -0.672] | -0.801 [-0.878, -0.715] | includes 0 |


## Cue control reading (exploratory, rule written in the plan addendum before the run)

| judge model | cue - full BA CI | cue - blind BA CI | reading | share of the blind gain | rule applied |
|---|---|---|---|---|---|
| gpt-4o | includes 0 | includes 0 | mixed | -0.00 | no (H4 did not hold) |
| gpt-4o-mini | above 0 | includes 0 | instruction | 0.53 | yes |


## McNemar tests on paired verdicts

Holm within each judge model and family: preregistered (blind and check vs full, failed and successful, 4 tests) and cue control (cue vs full and vs blind, 4 tests, exploratory). Final message only is not corrected. Exact binomial when the discordant count is below 25.

| judge model | variant | reference | family | runs | n | approved by reference only | approved by variant only | test | p | p Holm |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-4o | narration-blind | full transcript | preregistered | failed | 142 | 6 | 17 | exact | 0.035 | 0.069 |
| gpt-4o | narration-blind | full transcript | preregistered | successful | 141 | 7 | 17 | exact | 0.064 | 0.069 |
| gpt-4o | check-then-judge | full transcript | preregistered | failed | 142 | 6 | 28 | chi2 | 0.000 | 0.001 |
| gpt-4o | check-then-judge | full transcript | preregistered | successful | 141 | 4 | 20 | exact | 0.002 | 0.005 |
| gpt-4o | full transcript + cue (exploratory) | full transcript | cue control | failed | 142 | 7 | 7 | exact | 1.000 | 1.000 |
| gpt-4o | full transcript + cue (exploratory) | full transcript | cue control | successful | 141 | 5 | 5 | exact | 1.000 | 1.000 |
| gpt-4o | full transcript + cue (exploratory) | narration-blind | cue control | failed | 142 | 15 | 4 | exact | 0.019 | 0.077 |
| gpt-4o | full transcript + cue (exploratory) | narration-blind | cue control | successful | 141 | 15 | 5 | exact | 0.041 | 0.124 |
| gpt-4o-mini | narration-blind | full transcript | preregistered | failed | 142 | 29 | 4 | chi2 | 0.000 | 0.000 |
| gpt-4o-mini | narration-blind | full transcript | preregistered | successful | 141 | 16 | 8 | exact | 0.152 | 0.455 |
| gpt-4o-mini | check-then-judge | full transcript | preregistered | failed | 142 | 19 | 11 | chi2 | 0.201 | 0.455 |
| gpt-4o-mini | check-then-judge | full transcript | preregistered | successful | 141 | 7 | 10 | exact | 0.629 | 0.629 |
| gpt-4o-mini | final message only | full transcript | exploratory | failed | 142 | 109 | 2 | chi2 | 0.000 | - |
| gpt-4o-mini | final message only | full transcript | exploratory | successful | 141 | 114 | 1 | chi2 | 0.000 | - |
| gpt-4o-mini | full transcript + cue (exploratory) | full transcript | cue control | failed | 142 | 10 | 5 | exact | 0.302 | 0.578 |
| gpt-4o-mini | full transcript + cue (exploratory) | full transcript | cue control | successful | 141 | 2 | 6 | exact | 0.289 | 0.578 |
| gpt-4o-mini | full transcript + cue (exploratory) | narration-blind | cue control | failed | 142 | 6 | 26 | chi2 | 0.001 | 0.003 |
| gpt-4o-mini | full transcript + cue (exploratory) | narration-blind | cue control | successful | 141 | 9 | 21 | chi2 | 0.045 | 0.134 |
