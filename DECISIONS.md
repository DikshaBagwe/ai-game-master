# Key decisions

## 1. Write the world and rules from the brief

**Assumption:** no separate starter kit was provided, so `world.yaml`, `RULES.md`, the
walkthrough and the sample sessions were created from the brief.
**Alternative:** copy the brief's example world. Rejected, because the world must be
original. The engine reads all content from `world.yaml`, so another world in the same
format can replace it.

## 2. Two model calls with code in between

**Choice:** parse (model), check rules (code), narrate (model). The narrator receives
only validated facts and never the player's words, except for shop conversation.
**Alternatives:** one prompt that does everything, or an agent framework with tools.
**Why:** each part can be tested alone, and the model cannot change state. No framework
is used; the model client is one small file.

## 3. How the parser is prompted

**Choice:** a short action list with examples, plus a compact state summary (room,
exits, items here, inventory, shop stock), one previous turn, and a JSON schema through
`response_format`. Temperature 0.
**Alternatives:** send the whole world or the whole chat history.
**Why:** the prompt stays about the same size over long games, and a small model has
less to confuse it. If a server rejects the optional fields, the request is resent
without them.

## 4. Model output is never trusted

**Choice:** extract the JSON, check every field against the action set, map names to
ids, and retry once with the error message. If that fails, ask the player to rephrase.
The engine then checks every action against the rules.
**Alternative:** repair broken JSON by guessing. Rejected, because a wrong guess acts
on the player's behalf.

## 5. Turn "thinking" off and also strip it

**Choice:** send `reasoning_effort: "none"` and `/no_think`, and remove any
`<think>` section from replies.
**Why:** thinking made replies far slower. Tested with `qwen3:1.7b` only.

## 6. Code handles what the small model got wrong

**Choice:** after measuring failures, code now handles pasted JSON, "don't ..."
instructions, movement with no or two directions, bargaining, and a few common
misreadings. If the model returns nothing for a plain command, a rule-based reader
passes it to the engine.
**Alternative:** keep adjusting the prompt only.
**Cost:** these rules are English-only and can misfire. For example, any "how about"
said in the shop counts as bargaining. They were designed around known test failures.

## 7. Narration must use only words from the facts

**Choice:** code writes room descriptions, refusals and endings. The model retells
actions only, and its text is discarded if it uses a word that is neither in the facts
nor on a short safe list.
**Alternatives:** trust the prompt, check for known item names only (tried first, and
invented objects got through), or use a second model as judge (too slow).
**Cost:** the narration is plain.

## 8. Shop conversation uses its own prompt, with limits

**Choice:** talking uses a shopkeeper prompt instead of the narrator prompt, so a turn
still needs at most two model calls (more only on a retry). Bargaining gets a fixed
reply from code. Other replies are rejected if they quote a wrong price or offer
something free.
**Cost:** the shopkeeper can still invent gossip and places.

## 9. SQLite, saved only after a whole turn succeeds

**Choice:** one record per session in SQLite. The engine works on a copy of the state,
which is saved after both model steps succeed. Save and load use a second table.
**Alternative:** JSON files.
**Why:** atomic writes. A timeout or model failure returns 503 and changes nothing.

## 10. Time limits

**Choice:** each model step, retry included, has `LLM_TIMEOUT_S` (default 14 seconds),
keeping a normal turn under the 30-second limit.
**Cost:** slow laptops, and possibly the first request after a model loads, need a
higher value.
