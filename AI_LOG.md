# AI usage log

## Tools and what they did

| Tool | Used for |
|---|---|
| Claude Code (Claude Sonnet 5.5) | Explaining the brief, planning, designing the world and rules, writing the code, tests, evals, web page and drafts of these documents, running tests and evals |
| Ollama with `qwen3:1.7b` | The model inside the game |
| Ollama with `qwen3:4b` | Tried; it did not complete a game turn on this laptop |

The AI wrote nearly all of the code. My part: I carefully studied the provided PDF
brief, directed the work, approved the world and rules, checked the code, installed
Ollama and the models, and played the game in the browser.

## Example prompts

My prompts to Claude Code, as typed:

1. "they have said that there is no separate test kit ,so we have to rely on this one source only"
   Led to writing the world, rules and sample sessions from the brief.
2. "yes proceed but first explain the build plan in short"
   Led to a step-by-step plan with the rule engine built first.
3. "so how do you plan to fix those imperfect details"
   Led to a measure-first plan for narration and command mistakes.
4. "but in the localhost I am not able to start new game"
   Led to a visible "New game started" message and a fix for the browser keeping old files.

## Where the AI was wrong, and how it was caught

| What went wrong | How it was caught | Fix |
|---|---|---|
| The shopkeeper price check let "Just 1 coin" through, because it allowed the sell price of items the player did not have | A unit test failed | Only carried items count |
| A scripted edit broke a line in `prompts.py` | The test run failed to import it | Line rewritten |
| The shopkeeper agreed to "one coin" and "two coins" because only digits were checked | Reading eval output | Number words checked; bargaining gets a fixed reply |
| A prompt change made "don't take the lantern" take it | The second eval run | Handled in code |
| Claude told me to wait for a message showing `0.0.0.0:8000` without saying it is not a browser address | I opened it and got an error | Use `localhost:8000` |

## Hours spent

**Hours:** about 4–5 so far.
