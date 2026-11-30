# Product brief: The Quiet Bell of Mossford Mill

## The player

Someone who enjoys a short puzzle story and wants to type the way they talk, without
learning command words. One game takes about 30 commands on the winning route.

## What makes it fun

- A clear goal from the first screen: make the silent bell ring.
- A small chain of puzzles: light a lantern, earn money, open two doors, repair a wheel.
- Real choices: five inventory slots, a dark pit that costs health, and limited coins.
- A shopkeeper to talk to, with a personality.

## What makes it fair

- Code enforces every rule. No wording, argument or trick changes coins, items or rules.
- The story never claims an action succeeded when it failed.
- When a command is unclear, the game asks instead of guessing.
- A refused action costs nothing, and the reason is given in the story's voice.
- Items needed to finish cannot be sold.

One gap remains: repeatedly buying back and reselling the same goods loses coins each
time and could leave too little for the silver key. Saving the game protects against it.

## What was built

- An original world of 8 rooms, 12 items, 2 locked doors and 1 shopkeeper, defined in
  `world.yaml`. No separate starter kit was available, so the world, rules and sample
  sessions were written from the brief.
- A rule engine, an AI parser and narrator, the three required API endpoints, saving,
  a web page with a debug panel, unit tests and an eval runner.

## What was cut, and why

| Cut | Why |
|---|---|
| Colourful narration | The small model invented objects and conditions. Truthfulness came first |
| Streaming narration | The story is checked before it is shown |
| Hint command | Optional, and less important than correct rules |
| Docker setup | One Makefile covers the requirement |

## What to do next

1. Livelier narration: write several accurate variations per event in `world.yaml`, and
   widen the list of allowed words carefully.
2. Test and tune with `qwen3:4b` on faster hardware.
3. Load the model at startup so the first turn is not slow.
4. Collect unfamiliar phrasings from real players and add them to the evals.
