"""Rule-based stand-in for the model, used when MOCK_LLM=1.

It understands simple commands only. It is not meant to be clever.
"""

import re

from app.ai import ParseResult
from app.engine import ActionResult, Engine
from app.narration import template
from app.resolve import DIRECTIONS, Ambiguous, resolve_room, resolve_thing
from app.resolve import clean as _clean
from app.state import GameState
from app.world import World

# Longer phrases come first so that "pick up" wins over "pick".
VERBS = [
    ("move", ["go", "walk", "head", "move", "run", "climb", "enter", "travel", "return"]),
    ("take", ["pick up", "take", "grab", "get", "collect"]),
    ("drop", ["put down", "drop", "leave", "discard"]),
    ("buy", ["buy", "purchase"]),
    ("sell", ["sell"]),
    ("eat", ["eat", "consume"]),
    ("ring", ["ring"]),
    ("unlock", ["unlock", "open"]),
    ("use", ["use", "fit", "put", "insert", "attach", "light", "pour"]),
    ("look", ["look at", "look around", "look", "examine", "inspect", "read"]),
    ("inventory", ["inventory", "what am i carrying", "check my bag", "i"]),
    ("talk", ["talk to", "speak to", "talk", "ask", "say", "tell", "greet", "hello", "hi"]),
]

CARRY_OVER = {"take", "drop", "buy", "sell"}  # "take the apple and the key"
class MockAI:
    def __init__(self, world: World):
        self.world = world
        self.engine = Engine(world)

    # ----- parsing ---------------------------------------------------------

    def parse(
        self, text: str, state: GameState, history: dict | None = None
    ) -> ParseResult:
        lowered = text.lower().strip().rstrip(".!?")
        verb, rest = self._split_verb(lowered)
        if verb == "talk":  # keep the whole message together
            clauses = [lowered]
        else:
            clauses = re.split(r"\s*(?:,|;|\.|\band then\b|\bthen\b|\band\b)\s*", lowered)

        actions: list[dict] = []
        projected = state  # what the world will look like after earlier clauses
        last_verb, last_item = None, None
        try:
            for clause in filter(None, clauses):
                verb, rest = self._split_verb(clause)
                if verb is None and last_verb in CARRY_OVER:
                    verb, rest = last_verb, clause
                if verb is None:
                    break
                if re.fullmatch(r"(it|them|that)", rest):
                    if last_item is None:
                        return ParseResult(question=f"What do you want to {verb}?")
                    rest = self.world.name_of(last_item)
                action = self._action(verb, rest, clause, projected)
                if action is None:
                    return ParseResult(question=f"What do you want to {verb}?")
                actions.append(action)
                projected, _ = self.engine.run(projected, [action])
                last_verb = verb
                last_item = action["args"].get("item", last_item)
        except Ambiguous as unclear:
            names = [self.world.name_of(option) for option in unclear.options]
            return ParseResult(
                question="Which do you mean: the " + " or the ".join(names) + "?",
                unclear=unclear.phrase,
                options=unclear.options,
            )
        return ParseResult(actions=actions, debug={"parser": "mock"})

    def _split_verb(self, clause: str) -> tuple[str | None, str]:
        clause = re.sub(r"^(please|i want to|i'd like to|let's)\s+", "", clause.strip())
        if clause in DIRECTIONS:
            return "move", clause
        for verb, phrases in VERBS:
            for phrase in phrases:
                if clause == phrase or clause.startswith(phrase + " "):
                    return verb, clause[len(phrase):].strip()
        return None, clause

    def _action(self, verb: str, rest: str, clause: str, state: GameState) -> dict | None:
        here = state.room_items[state.room]
        carried = state.inventory
        shop = self.world.shop

        if verb == "inventory":
            return _act("inventory")
        if verb == "talk":
            return _act("talk", npc=shop["id"], message=clause)
        if verb == "look":
            rest = _clean(re.sub(r"^(at|around)\b", "", rest))
            if rest in ("", "room", "here", "around"):
                return _act("look")
            scope = here + carried + self.world.rooms[state.room].get("fixtures", [])
            return _act("look", target=self._resolve(rest, scope + list(state.stock)))
        if verb == "move":
            return self._move(rest)
        if verb == "ring":
            return _act("use", item="bell_clapper", target="silent_bell") if rest else None
        if verb == "unlock":
            return self._unlock(rest, state)

        if not rest:
            return None
        if verb == "take":
            return _act("take", item=self._resolve(rest, here))
        if verb == "drop":
            return _act("drop", item=self._resolve(re.sub(r"\bhere$", "", rest), carried))
        if verb == "eat":
            return _act("use", item=self._resolve(rest, carried))
        if verb in ("buy", "sell"):
            rest = re.sub(r"\b(from|to) .*$", "", rest)
            scope = list(state.stock) if verb == "buy" else carried
            return _act("trade", npc=shop["id"], item=self._resolve(rest, scope), mode=verb)

        parts = re.split(r"\s+(?:on|with|in|into|to)\s+", rest, maxsplit=1)
        # "light the lantern with the oil" names the target first.
        if clause.startswith("light") and len(parts) == 2:
            parts.reverse()
        item = self._resolve(parts[0], carried)
        if len(parts) == 1:
            return _act("use", item=item)
        return _act("use", item=item, target=self._target(parts[1], state))

    def _move(self, rest: str) -> dict | None:
        words = _clean(re.sub(r"\b(back|to|towards|into)\b", " ", rest))
        if not words:
            return None
        if words.split()[0] in DIRECTIONS:
            return _act("move", direction=DIRECTIONS[words.split()[0]])
        return _act("move", room=resolve_room(self.world, words) or words)

    def _unlock(self, rest: str, state: GameState) -> dict | None:
        parts = re.split(r"\s+with\s+", rest, maxsplit=1)
        door = _clean(re.sub(r"\b(door|gate|way)\b", " ", parts[0]))
        keys = [i for i in state.inventory
                if i in self.world.rooms[state.room].get("locked", {}).values()]
        if len(parts) == 2:
            key = self._resolve(parts[1], state.inventory)
        elif len(keys) == 1:
            key = keys[0]
        elif keys:
            raise Ambiguous("door", keys)
        else:
            return None
        if not door:
            return _act("use", item=key)
        return _act("use", item=key, target=self._target(door, state))

    def _target(self, phrase: str, state: GameState) -> str:
        phrase = _clean(re.sub(r"\b(door|gate)\b", " ", phrase))
        if phrase in DIRECTIONS:
            return DIRECTIONS[phrase]
        room_id = resolve_room(self.world, phrase)
        if room_id:
            return room_id
        scope = state.inventory + state.room_items[state.room]
        return self._resolve(phrase, scope + self.world.rooms[state.room].get("fixtures", []))

    def _resolve(self, phrase: str, scope: list[str]) -> str:
        return resolve_thing(self.world, phrase, scope)

    # ----- narration -------------------------------------------------------

    def narrate(
        self, text: str, results: list[ActionResult], state: GameState
    ) -> tuple[str, dict]:
        return template(self.engine, results, state), {"narrator": "mock"}


def _act(kind: str, **args) -> dict:
    return {"type": kind, "args": args}
