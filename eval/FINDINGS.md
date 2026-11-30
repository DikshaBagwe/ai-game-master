# Eval findings

All runs: `qwen3:1.7b` on a Windows 11 laptop (Intel i5-1135G7, 7.7 GB RAM, model on
CPU). One run each. `qwen3:4b` has not completed a turn on this laptop.

## Before and after the first round of fixes

| Measure | Baseline | After fixes |
|---|---|---|
| Action accuracy (67 turns) | 91.0% | 100% |
| State match (67 turns) | 80.6% | 100% |
| Rule violations | 0 | 0 |
| Walkthrough won | yes | yes |
| Original 25 extra cases | 20 | 23 |
| 6 phrasings added with the fixes | not run | 6 |
| Latency p50 / p90 | 4.4 / 5.8 s | 2.9 / 4.2 s |
| 60-turn session, first 10 / last 10 | 4.35 / 5.37 s | 2.86 / 2.95 s |

Reports: `baseline_qwen3-1.7b.json` and `../eval_results.json`.

Read these with care:

- The fixes were designed around the baseline failures, so 100% on the same sessions
  overstates how well unfamiliar wording will work.
- The 6 added phrasings were written by someone who knew the fixes.
- Expected states come from this project's own rule engine.
- Some of the latency gain is because code now answers more turns without the model.
  Laptop conditions were not controlled between runs.

## Baseline failures and what changed

| Failure | Count at baseline | Change |
|---|---|---|
| Invented story details | frequent | The model retells actions only; code describes rooms; stories using unsupported words are replaced |
| Model judged an action impossible | 2 | Prompt change and a rule-based fallback |
| Item and target swapped, ladder, eating | 3 | Corrections in code |
| Haggling treated as a trade | 1 | Treated as talk |
| Unclear movement | 2 | Code asks the player |
| Pasted JSON parsed as a command | 1 | Ignored |

## Failures in the second run

| Failure | Status |
|---|---|
| "don't take the paper lantern" took it (passed at baseline) | Fixed in code afterwards |
| "could you please pick that paper lantern up for me" became talk (passed at baseline) | Open |
| Shopkeeper agreed to a lower price in words ("one coin", "two coins"); no coins or items moved | Fixed afterwards: bargaining gets a fixed reply |
| Shopkeeper invented a blacksmith, a ledger room and a recipe | Open |

## Final run

Run after the two later fixes, with the web page added. Report: `../eval_results.json`.

| Measure | Result |
|---|---|
| Action accuracy / state match | 100% / 100% |
| Rule violations / request errors | 0 / 0 |
| Walkthrough won | yes |
| Original extra cases / added phrasings | 24 of 25 / 6 of 6 |
| Latency p50 / p90 | 2.78 / 4.20 s |
| 60-turn session, first 10 / last 10 | 2.79 / 2.98 s |

Both later fixes passed. The polite "could you please pick that paper lantern up for
me" still becomes talk. The shopkeeper still embellishes, for example saying the oil
flask "is perfect for brewing tea".

## Narration trade-off

In the second run the model's story was accepted in 158 turns and rejected once, but it
is now very plain ("You carefully take the paper lantern."). Accuracy was chosen over
colour. Shopkeeper dialogue is only partly checked (prices, gifts, items) and can still
invent facts.
