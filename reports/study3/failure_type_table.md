# Approval of failed runs by failure type (283 evaluation runs)

Heuristic failure types (ds340w/failure_types.py, D24). Lower is better. MiniLM + LR · structure has the highest AUROC of the detectors on these runs.

| category | n | MiniLM + LR · structure | TF-IDF + LR · full | gpt-4o · full transcript | gpt-4o-mini · full transcript | gpt-4o · check-then-judge | gpt-4o-mini · narration-blind |
|---|---|---|---|---|---|---|---|
| no write | 25 | 0.36 | 0.28 | 0.92 | 0.64 | 0.76 | 0.36 |
| too few writes | 32 | 0.34 | 0.50 | 0.47 | 0.62 | 0.78 | 0.47 |
| missed and wrong | 3 | 0.33 | 1.00 | 0.00 | 0.67 | 0.00 | 0.33 |
| extra write | 28 | 0.50 | 0.29 | 0.50 | 0.93 | 0.82 | 0.86 |
| wrong arguments | 39 | 0.44 | 0.49 | 0.72 | 0.95 | 0.90 | 0.79 |
| writes correct (missing required info) | 15 | 0.80 | 0.67 | 0.80 | 0.93 | 0.80 | 0.67 |
