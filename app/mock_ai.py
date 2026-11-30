"""Rule-based stand-in for the model, used when MOCK_LLM=1.

It understands simple commands only. It is not meant to be clever.
"""

import re

from app.ai import ParseResult
from app.engine import ActionResult, Engine
from app.state import GameState
from app.world import World

DIRECTIONS = {
    "north": "north", "n": "north", "south": "south", "s": "south",
    "east": "east", "e": "east", "west": "west", "w": "west",
    "up": "up", "u": "up", "upstairs": "up",
    "down": "down", "d": "down", "downstairs": "down",
}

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
ARTICLES = r"\b(the|a|an|some|my|this|that)\b"


class Ambiguous(Exception):
    def __init__(self, phrase: str, options: list[str]):
        super().__init__(phrase)
        self.phrase = phrase
        self.options = options


class MockAI:
    def __init__(self, world: World):
        self.world = world
        self.engine = Engine(world)

    # ----- parsing ---------------------------------------------------------

    def parse(self, text: str, state: GameState) -> ParseResult:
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
        for room_id, room in self.world.rooms.items():
            name = room["name"].lower()
            if words in (name, room_id.replace("_", " ")) or words in name.split():
                return _act("move", room=room_id)
        return _act("move", room=words)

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
        for room_id, room in self.world.rooms.items():
            if phrase in (room["name"].lower(), room_id) or phrase in room["name"].lower().split():
                return room_id
        scope = state.inventory + state.room_items[state.room]
        return self._resolve(phrase, scope + self.world.rooms[state.room].get("fixtures", []))

    def _resolve(self, phrase: str, scope: list[str]) -> str:
        """Match words to an item or fixture id, preferring things within reach."""
        phrase = _clean(phrase)
        things = {**self.world.items, **self.world.fixtures}
        for matches in (
            [i for i, t in things.items() if phrase in (t["name"], i)],
            [i for i, t in things.items() if phrase in t.get("aliases", [])],
        ):
            reachable = [i for i in matches if i in scope]
            if len(reachable) > 1:
                raise Ambiguous(phrase, reachable)
            if matches:
                return (reachable or matches)[0]
        return phrase.replace(" ", "_")  # the engine will reject it

    # ----- narration -------------------------------------------------------

    def narrate(
        self, text: str, results: list[ActionResult], state: GameState
    ) -> tuple[str, dict]:
        lines = []
        for result in results:
            if not result.valid:
                lines.append(REFUSALS.get(result.reason, "That doesn't work."))
            elif result.type == "talk":
                lines.append(self._shop_reply(state))
            else:
                lines.append(result.event)
                if result.type == "move" and state.status == "playing":
                    lines.append(self.engine.describe_room(state))
        if not results:
            lines.append("The mill creaks. You are not sure how to do that.")
        return " ".join(lines), {"narrator": "mock"}

    def _shop_reply(self, state: GameState) -> str:
        wares = ", ".join(
            f"the {self.world.name_of(i)} for {price}" for i, price in state.stock.items()
        )
        offer = f"Today I have {wares}." if wares else "My shelves are bare today."
        return f'{self.world.shop["name"]} beams. "Lovely to see you! {offer} No discounts, dear."'


REFUSALS = {
    "no_exit": "There is no way through in that direction.",
    "locked": "The door won't budge. It is locked.",
    "already_unlocked": "That way is already open.",
    "unknown_item": "You know of no such thing.",
    "not_here": "You can't find that here.",
    "not_portable": "It is far too heavy or fixed to carry.",
    "already_carried": "You are already carrying it.",
    "not_carried": "You aren't carrying that.",
    "inventory_full": "Your arms are full. Something must be put down first.",
    "cannot_use": "Nothing happens.",
    "requirement_not_met": "It's no use yet. Something else needs doing first.",
    "health_full": "You feel perfectly well, so you save it for later.",
    "no_npc": "There is no one here to deal with.",
    "not_in_stock": "That isn't for sale.",
    "not_enough_coins": "Your purse is too light for that.",
    "not_sellable": '"Oh, I couldn\'t buy that," comes the reply.',
    "game_over": "The tale has already ended.",
    "invalid_action": "You hesitate, unsure what to do.",
}


def _act(kind: str, **args) -> dict:
    return {"type": kind, "args": args}


def _clean(phrase: str) -> str:
    return " ".join(re.sub(ARTICLES, " ", phrase).split())
