# The Quiet Bell of Mossford Mill

A text adventure where you type in plain English, a small local model narrates, and code
enforces every rule.

**Demo video:** <https://drive.google.com/file/d/1qgfSwcUCSrieB3V1pgAsjZWqiWmSltp_/view?usp=sharing>

## Setup

You need Python 3.10 or newer, [Ollama](https://ollama.com/download) and `make`. From
the unzipped project folder:

```sh
ollama pull qwen3:4b
make run
```

Open <http://localhost:8000>. `make run` creates a virtual environment and installs the
dependencies the first time.

Without a model:

```sh
MOCK_LLM=1 make run
```

**Windows without `make`** (PowerShell):

```powershell
pip install -r requirements.txt
```

```powershell
python -m app
```

For mock mode, run `$env:MOCK_LLM="1"` first.

**Slow laptop?** Before starting, set `LLM_TIMEOUT_S=120`, or pull `qwen3:1.7b` and set
`LLM_MODEL=qwen3:1.7b`. Settings are read from environment variables; `.env.example`
lists them all. The app does not load a `.env` file itself.

| Task | With make | Without make |
|---|---|---|
| Unit tests (no model) | `make test` | `python -m unittest` |
| Evals (app must be running) | `make eval` | `python -m eval.run_eval` |

## Architecture

```
player text
   |
   v
parser  (code shortcuts, else model call 1)
   |
schema check  (code)
   |
rule engine  (code)  <->  state in SQLite
   |
narrator  (model call 2, then truth check; code writes rooms, refusals, endings)
   |
reply
```

| Path | Role |
|---|---|
| `world.yaml`, `RULES.md` | Game content and rules |
| `app/engine.py`, `app/state.py`, `app/world.py` | Rules, state, world loading |
| `app/llm_ai.py`, `app/llm.py`, `app/prompts.py` | Model parser and narrator |
| `app/intent.py`, `app/repairs.py`, `app/grounding.py` | Code checks around the model |
| `app/mock_ai.py` | Rule-based stand-in for `MOCK_LLM=1` |
| `app/game.py`, `app/store.py`, `app/main.py` | Turn flow, storage, API |
| `app/static/` | Web page |
| `tests/`, `eval/` | Unit tests and evals |

API: `GET /api/health`, `POST /api/new`, `POST /api/turn`. The page also uses
`/api/world`, `/api/state`, `/api/debug`, `/api/save` and `/api/load`. Every turn is
logged to `logs/turns.jsonl`.

## Screenshots

Normal play, with the status and debug panels:

![Taking an item and running three actions in one command](screenshots/play.png)

A refused purchase and a refused bargain:

![The shopkeeper keeping her prices](screenshots/rejected.png)

An unclear command:

![The game asking where the player wants to go](screenshots/question.png)

## Eval findings

Final run: `qwen3:1.7b` on a Windows 11 laptop (i5-1135G7, 7.7 GB RAM, CPU), one run.

| Measure | Baseline | Final |
|---|---|---|
| Action accuracy (67 turns) | 91.0% | 100% |
| State match (67 turns) | 80.6% | 100% |
| Rule violations | 0 | 0 |
| Walkthrough won | yes | yes |
| Original 25 extra cases | 20 | 24 |
| 6 phrasings added with the fixes | not run | 6 |
| Latency p50 / p90 | 4.4 / 5.8 s | 2.8 / 4.2 s |
| 60-turn session, first 10 / last 10 | 4.35 / 5.37 s | 2.79 / 2.98 s |

The final figures are optimistic: the fixes were designed around the baseline failures.

| Failure type | How often | What changed |
|---|---|---|
| Story invented details | frequent at baseline | Code writes rooms; stories with unsupported words are replaced |
| Model judged an action impossible | 2 of 67 | Prompt change and rule-based fallback |
| Swapped item and target, ladder, eating | 3 of 67 | Corrections in code |
| Unclear movement not questioned | 2 of 25 | Code asks |
| Bargaining or pasted JSON acted on | 2 of 25 | Treated as talk, or ignored |
| Polite "could you please pick ... up" read as talk | 1 of 25, final run | Open |
| Shopkeeper adds invented remarks | seen in the final run | Open |

Full report: `eval_results.json`. History: [eval/FINDINGS.md](eval/FINDINGS.md).

## Known limitations

- **Model:** measured with `qwen3:1.7b` only. `qwen3:4b` did not complete a turn on the
  development laptop (7.7 GB RAM, CPU), so its accuracy and speed are unknown.
- **Optimistic scores:** several fixes were designed around the sample sessions, and the
  expected states come from this project's own engine.
- **Plain narration:** truthfulness was chosen over colour.
- **Truth checks are heuristics:** a story built from allowed words could still be
  misleading, and the shopkeeper can invent gossip and places.
- **Code shortcuts are English-only** and can misfire, for example treating "how about"
  in the shop as bargaining.
- **First turn:** the model is not preloaded, so the first request may exceed the
  timeout and return 503. Retrying works once it has loaded.
- **Coins:** repeatedly buying back and reselling goods could leave too few coins for
  the silver key.
- **Debug panel** shows turns from the current page visit only.
- **Not verified:** macOS, Linux and Firefox. `make test`, including the dependency
  install, was checked on Windows only.
