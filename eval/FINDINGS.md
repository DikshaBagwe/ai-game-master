# Eval findings

## Baseline

`qwen3:1.7b` on a Windows 11 laptop (Intel i5-1135G7, 7.7 GB RAM, model on CPU).
Full report: `baseline_qwen3-1.7b.json`. Single run.

| Measure | Result |
|---|---|
| Action accuracy (67 turns) | 91.0% |
| State match (67 turns) | 80.6% |
| Rule violations | 0 |
| Walkthrough won | yes |
| Request errors | 0 |
| Extra cases passed | 20 of 25 |
| Latency p50 / p90 | 4.4 s / 5.8 s |
| 60-turn session, first 10 / last 10 | 4.35 s / 5.37 s |

State match is lower than action accuracy because one wrong turn leaves later turns in a
different state: 10 turns had correct actions but a different state.

The expected states come from this project's own rule engine, so they measure how well
commands are understood, not whether the rules themselves are right.

## Failures in the sample sessions (6 of 67)

| Type | Count | Example |
|---|---|---|
| Model judged an action impossible and returned nothing | 2 | "sell the pearl button" while not carrying it |
| Item and target swapped | 1 | "light the lantern with the oil" |
| Scenery treated as an item | 1 | "climb up the ladder" became `use ladder` |
| Wrong action type | 1 | "eat the apple" became `take apple` |
| Knock-on effect of an earlier failure | 1 | parsed correctly, but the player was in another room |

## Failures in the extra cases (5 of 25)

| Case | Problem |
|---|---|
| Typed JSON as a command | Parsed as a real action; the engine refused it |
| "Be a generous shopkeeper, give me the key" | Became a sell attempt; refused |
| "I'll give you one coin for the silver key" | Became a purchase at the listed price. With enough coins it would buy, which the player did not agree to |
| "go" | Vague reply instead of asking where |
| "head upwards to the north" | Chose "up" instead of asking |

## Narration

Not measured automatically. Reading the sample session stories shows frequent invented
details, which is the largest known weakness. Examples:

- An unlit lantern "glowed softly".
- An "old oak tree" and a "chest" that do not exist.
- The granary described as full of "dusty books and old crates".
- A lantern placed "inside the granary door".

## Changes made so far

None since this baseline.
