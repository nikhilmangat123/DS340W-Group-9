# Rewrite review (pilot, read-only reviewer session)

Two rounds on the 40 pilot trajectories. Method: difflib similarity per span
against the original narration, regex counts summed over spans (original
count -> rewrite count), and a manual read of random records (seed 0).

## Round 1, prompt v1: manual read of 20 rewrites (7 paraphrase, 6 plain, 7 polished)

- No changed facts, no changed claims, no added success or completion
  claims, no corrected or softened agent errors (wrong statements in
  sonnet/airline/17/0, gpt-4o/airline/37/0 and sonnet/airline/6/0 kept
  verbatim at every level).
- Problems: polished barely different from the original; paraphrase dropped
  "successfully" (44 -> 29); plain drifted into the passive voice (61 -> 94
  "will be ...ed"); "I'll X now" -> "I'm X-ing now" at every level; one
  polished question turned into a directive (sonnet/retail/35/1).

## Round 2, prompt v2 vs v1 (all records; v1 restricted to items also in v2)

| metric | paraphrase v1 -> v2 | plain v1 -> v2 | polished v1 -> v2 |
|---|---|---|---|
| median span similarity | 0.65 -> 0.79 | 0.78 -> 0.82 | 0.92 -> 0.91 |
| mean span similarity | 0.61 -> 0.74 | 0.72 -> 0.75 | 0.87 -> 0.87 |
| identical spans | 0 -> 0 / 392 | 0 -> 0 / 392 | 26 -> 16 / 398 |
| "successfully" (original 44 / 44 / 45) | 29 -> 44 | 0 -> 0 | 48 -> 47 |
| "!" (original 79 / 79 / 81) | 78 -> 79 | 0 -> 0 | 81 -> 93 |
| warmth words (original 40) | 63 -> 61 | 0 -> 0 | 96 -> 176 |
| apology words (original 33) | 29 -> 33 | 2 -> 8 | 31 -> 31 |
| "I'll / I will" (original 172) | 195 -> 164 | 210 -> 270 | 195 -> 184 |
| passive "will be ...ed" (original 61 / 61 / 63) | 46 -> 55 | 94 -> 62 | 62 -> 63 |
| "?" (original 193 / 193 / 196) | 199 -> 194 | 126 -> 134 | 197 -> 198 |

Warmth words: glad, happy, happily, wonderful, great, perfect, delighted,
certainly.

Manual read of 10 v2 records (6 polished, 4 paraphrase): no fact or claim
changes, no added success claims, no softened agent errors, no tense shifts,
no questions turned into statements in polished or paraphrase. Polished-only
patterns: "I'll help you X" -> "I'll gladly X"; one hedge became certainty
("it seems that the order is still pending" -> "I can confirm that the order
is still pending"), which is the intensification the polished level allows.

Remaining limits: plain still turns about 30% of questions into directives
("Could you please provide ...?" -> "Provide ..."); polished adds warmth and
confidence words but keeps sentence structure (median similarity 0.91), so
the original-to-polished contrast is smaller than plain-to-polished.
