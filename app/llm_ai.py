"""The model-backed parser and narrator.

Nothing the model returns is trusted: actions are checked against the schema
here and against the rules in the engine, and stories are checked before use.
"""

import json
import re
import time

from app.ai import ParseResult
from app.engine import ActionResult, Engine
from app.intent import (
    is_haggling, is_refusal_to_act, looks_like_data, spoken_prices, unclear_movement,
)
from app.llm import LLMClient
from app.grounding import ungrounded
from app.narration import (
    NOT_UNDERSTOOD, haggle_reply, refusal, shop_reply, surroundings, template,
)
from app.prompts import (
    ACTION_TYPES, PARSE_SCHEMA, narrator_messages, parser_messages, shopkeeper_messages,
)
from app.repairs import fallback, repair
from app.resolve import DIRECTIONS, Ambiguous, clean, resolve_room, resolve_thing
from app.state import PLAYING, GameState
from app.world import World

MAX_ACTIONS = 10
MAX_STORY = 900
REPHRASE = "I didn't quite follow that. Could you say it another way?"
PRONOUNS = {"it", "them", "that"}
WHOLE_ROOM = {"", "around", "room", "here", "surroundings", "area"}
BAG = {"inventory", "bag", "pockets"}


class LLMAI:
    def __init__(self, world: World, client: LLMClient, timeout_s: float):
        self.world = world
        self.engine = Engine(world)
        self.client = client
        self.timeout_s = timeout_s  # limit for each of the two steps, retries included

    # ----- parsing ---------------------------------------------------------

    def parse(
        self, text: str, state: GameState, history: dict | None = None
    ) -> ParseResult:
        bare = re.fullmatch(r"(\w+(?: up)?) (it|them|that)[.!]?", text.strip().lower())
        if bare and not history:
            return ParseResult(question=f"What do you want to {bare.group(1)}?")

        if looks_like_data(text) or is_refusal_to_act(text):
            return ParseResult(debug={"parser": "code", "reason": "not a command"})
        question = unclear_movement(text)
        if question:
            return ParseResult(question=question, debug={"parser": "code"})
        if is_haggling(self.world, text, state):
            # Bargaining is conversation: nothing is bought or sold.
            talk = {"type": "talk", "args": {"npc": self.world.shop["id"], "message": text}}
            return ParseResult(actions=[talk], debug={"parser": "code", "reason": "haggling"})

        messages = parser_messages(self.world, state, text, history)
        deadline = time.monotonic() + self.timeout_s
        attempts = []
        for attempt in (1, 2):  # one retry, telling the model what was wrong
            if attempt == 2 and time.monotonic() >= deadline - 1:
                break
            raw = self.client.chat(messages, deadline, 400, 0.0, PARSE_SCHEMA)
            attempts.append(raw)
            debug = {"parser": "llm", "input": messages[:2], "output": attempts}
            try:
                actions, question = self._read_reply(raw, text, state)
            except Ambiguous as unclear:
                return self._ask_which(unclear, debug)
            except ValueError as error:
                debug.setdefault("errors", []).append(str(error))
                messages = messages + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": f"Invalid: {error}. Reply with corrected JSON."},
                ]
                continue
            actions = repair(self.world, actions, text)
            if not actions:
                actions = fallback(self.world, text, state)
                if actions:
                    debug["fallback"] = True
            if not actions and question:
                return ParseResult(question=question, debug=debug)
            try:
                self._check_ambiguity(actions, text, state)
            except Ambiguous as unclear:
                return self._ask_which(unclear, debug)
            return ParseResult(actions=actions, debug=debug)
        return ParseResult(
            question=REPHRASE, debug={"parser": "llm", "input": messages[:2], "output": attempts}
        )

    def _ask_which(self, unclear: Ambiguous, debug: dict) -> ParseResult:
        names = [self.world.name_of(option) for option in unclear.options]
        return ParseResult(
            question="Which do you mean: the " + " or the ".join(names) + "?",
            unclear=unclear.phrase, options=unclear.options, debug=debug,
        )

    def _read_reply(self, raw: str, text: str, state: GameState) -> tuple[list, str | None]:
        """Turn the model's reply into engine actions, or raise ValueError."""
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end < start:
            raise ValueError("no JSON object found")
        data = json.loads(raw[start:end + 1])  # JSONDecodeError is a ValueError
        if not isinstance(data, dict) or not isinstance(data.get("actions"), list):
            raise ValueError('expected an object with an "actions" list')
        if len(data["actions"]) > MAX_ACTIONS:
            raise ValueError("too many actions")

        actions, projected = [], state
        entries = data["actions"]
        for index, entry in enumerate(entries):
            action = self._read_action(entry, text, projected)
            if action["args"].get("item") in PRONOUNS:
                return [], f"What do you want to {action['type']}?"
            following = entries[index + 1] if index + 1 < len(entries) else None
            if self._is_needless_take(action, following, projected):
                continue
            actions.append(action)
            projected, _ = self.engine.run(projected, [action])
        question = data.get("question")
        return actions, self._player_question(question)

    @staticmethod
    def _player_question(question) -> str | None:
        """Show a model question only if it really is one, addressed to the player."""
        if not isinstance(question, str):
            return None
        question = question.strip()
        leaked = re.search(r"player|json|action|instruction|your role", question.lower())
        if not question.endswith("?") or len(question) > 200 or leaked:
            return None
        return question

    def _is_needless_take(self, action: dict, following, state: GameState) -> bool:
        """Small models often add "take X" before using an X that is already carried."""
        item = action["args"].get("item")
        if action["type"] != "take" or item not in state.inventory:
            return False
        if not isinstance(following, dict) or following.get("type") not in ("use", "drop"):
            return False
        words = str(following.get("item", ""))
        return resolve_thing(self.world, words, state.inventory) == item

    def _read_action(self, entry, text: str, state: GameState) -> dict:
        if not isinstance(entry, dict) or entry.get("type") not in ACTION_TYPES:
            raise ValueError("unknown action type")
        kind = entry["type"]
        # Accept fields at the top level or nested under "args".
        fields = {**entry, **entry["args"]} if isinstance(entry.get("args"), dict) else entry

        def get(name: str, required: bool = False) -> str | None:
            value = fields.get(name)
            if value is not None and not isinstance(value, str):
                raise ValueError(f'"{name}" must be a string')
            if required and not value:
                raise ValueError(f'{kind} needs "{name}"')
            return value or None

        shop_id = self.world.shop["id"]
        if kind == "inventory":
            args = {}
        elif kind == "talk":
            args = {"npc": shop_id, "message": get("message") or text}
        elif kind == "move":
            args = self._read_move(get("direction"), get("room"))
        elif kind == "look":
            target = get("target") or get("item")
            words = clean(target or "")
            if words in BAG:
                return {"type": "inventory", "args": {}}
            whole = words in WHOLE_ROOM or words == state.room
            args = {} if whole else {"target": self._thing(target, state)}
        elif kind == "trade":
            mode = (get("mode", True) or "").lower()
            if mode not in ("buy", "sell"):
                raise ValueError('"mode" must be buy or sell')
            scope = list(state.stock) if mode == "buy" else state.inventory
            item = resolve_thing(self.world, get("item", True), scope)
            args = {"npc": shop_id, "item": item, "mode": mode}
        else:  # take, drop, use
            scope = state.room_items[state.room] if kind == "take" else state.inventory
            args = {"item": resolve_thing(self.world, get("item", True), scope)}
            if kind == "use" and get("target"):
                args["target"] = self._thing(get("target"), state)
        return {"type": kind, "args": args}

    def _read_move(self, direction: str | None, room: str | None) -> dict:
        if direction:
            word = clean(direction)
            if word in DIRECTIONS:
                return {"direction": DIRECTIONS[word]}
            room = room or direction
        if not room:
            raise ValueError('move needs "direction" or "room"')
        if clean(room) in DIRECTIONS:
            return {"direction": DIRECTIONS[clean(room)]}
        return {"room": resolve_room(self.world, room) or room}

    def _thing(self, words: str, state: GameState) -> str:
        """A target may be a direction, a room, an item, a fixture or the shopkeeper."""
        phrase = clean(re.sub(r"\b(door|gate)\b", " ", words.lower())) or clean(words)
        if phrase in DIRECTIONS:
            return DIRECTIONS[phrase]
        if phrase in (self.world.shop["id"], self.world.shop["name"].lower()):
            return self.world.shop["id"]
        room_id = resolve_room(self.world, phrase)
        if room_id:
            return room_id
        room = self.world.rooms[state.room]
        scope = state.inventory + state.room_items[state.room] + room.get("fixtures", [])
        return resolve_thing(self.world, phrase, scope)

    def _check_ambiguity(self, actions: list, text: str, state: GameState) -> None:
        """Ask the player when the model silently picked one of two matching items."""
        said = text.lower()

        def mentions(word: str) -> bool:
            return re.search(rf"\b{re.escape(word)}\b", said) is not None

        projected = state
        for action in actions:
            kind, item = action["type"], action["args"].get("item")
            if kind == "take":
                scope = projected.room_items[projected.room]
            elif action["args"].get("mode") == "buy":
                scope = list(projected.stock)
            else:
                scope = projected.inventory
            if kind in ("take", "drop", "use", "trade") and item in scope:
                mine = self.world.items[item]
                for other in scope:
                    if other == item:
                        continue
                    theirs = self.world.items[other]
                    shared = set(mine.get("aliases", [])) & set(theirs.get("aliases", []))
                    used = sorted(word for word in shared if mentions(word))
                    unique = set(mine["name"].split()) - set(theirs["name"].split())
                    if used and not any(mentions(word) for word in unique):
                        raise Ambiguous(used[0], [item, other])
            projected, _ = self.engine.run(projected, [action])

    # ----- narration -------------------------------------------------------

    def narrate(
        self, text: str, results: list[ActionResult], state: GameState
    ) -> tuple[str, dict]:
        done = [r for r in results if r.valid]
        talk = next((r for r in done if r.type == "talk"), None)
        # Looking and checking the bag are pure facts, so code reports them.
        events = [r.event for r in done if r.type not in ("look", "inventory", "talk")]
        # Nothing for the model to tell: code writes the reply.
        if not talk and not events:
            story = template(self.engine, results, state) if results else NOT_UNDERSTOOD
            return self._finish(story, state), {"narrator": "template"}

        # Bargaining gets a fixed answer, so the shopkeeper can never agree to a deal.
        said = (talk.args.get("message") or text) if talk else ""
        if talk and is_haggling(self.world, said, state):
            others = [r for r in results if r is not talk]
            story = haggle_reply(self.engine, state)
            if others:
                story = f"{template(self.engine, others, state)} {story}"
            return self._finish(story, state), {"narrator": "template"}

        ending = self._ending(state)
        events = [e.removesuffix(" " + ending) if ending else e for e in events]
        if talk:
            messages = shopkeeper_messages(self.world, state, events, said)
            temperature = 0.3
        else:
            messages = narrator_messages(events)
            temperature = 0.2

        deadline = time.monotonic() + self.timeout_s
        raw = self.client.chat(messages, deadline, 160, temperature)
        debug = {"narrator": "llm", "input": messages, "output": raw}
        problem = self._story_problem(raw, events, state, bool(talk))
        if not problem and not talk:
            problem = ungrounded(raw, events)
        if problem:
            debug["rejected"] = problem
            story = " ".join([*events, *([shop_reply(self.engine, state)] if talk else [])])
        else:
            story = raw

        # Code, not the model, describes the room, other facts, failures and the ending.
        reported = [r.event for r in done if r.type in ("look", "inventory")]
        rest = [*reported, *surroundings(self.engine, results, state),
                *[refusal(r) for r in results if not r.valid]]
        return self._finish(" ".join([story, *rest]), state), debug

    def _ending(self, state: GameState) -> str | None:
        if state.status == PLAYING:
            return None
        return self.world.data["win" if state.status == "won" else "lose"]["text"]

    def _finish(self, story: str, state: GameState) -> str:
        """Make sure the closing message appears exactly when the game has ended."""
        ending = self._ending(state)
        if ending and ending not in story:
            story = f"{story} {ending}"
        return story.strip()

    def _story_problem(
        self, story: str, happened: list[str], state: GameState, talking: bool
    ) -> str | None:
        """Cheap truthfulness checks. Returns why the story is unusable, or None."""
        if not story or len(story) > MAX_STORY:
            return "empty or too long"
        if story.lstrip().startswith(("{", "[", "```")):
            return "not plain prose"
        lowered = story.lower()
        known = " ".join(happened).lower()
        visible = set(state.inventory) | set(state.room_items[state.room])
        if state.room == self.world.shop["room"]:
            visible |= set(state.stock)
        for item_id, item in self.world.items.items():
            name = item["name"].lower()
            if item_id not in visible and name in lowered and name not in known:
                return f"mentions an item that is not here: {name}"
        if state.status == PLAYING and re.search(r"you(?: have|'ve)? w[io]n\b", lowered):
            return "claims victory"
        if talking:
            allowed = {state.coins, *state.stock.values()}
            allowed |= {self.world.sell_price(i) for i in state.inventory
                        if self.world.items[i].get("sellable")}
            allowed |= {int(n) for n in re.findall(r"\d+", known)}
            if any(price not in allowed for price in spoken_prices(lowered)):
                return "quotes a price that does not exist"
            if re.search(r"for free|free of charge|on the house|\bit'?s yours\b", lowered):
                return "offers something for free"
        return None
