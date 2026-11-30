"""The rule engine: the only code allowed to change game state. See RULES.md.

Every handler checks all of its rules first and changes state only afterwards,
so a rejected action leaves the state untouched.
"""

from dataclasses import dataclass

from app.state import LOST, PLAYING, WON, GameState
from app.world import World


class Rejected(Exception):
    """An action broke a rule. `code` is the machine-readable reason."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class ActionResult:
    type: str
    args: dict
    valid: bool
    reason: str | None
    event: str  # plain-English fact about what happened, used by the narrator

    def public(self) -> dict:
        return {"type": self.type, "args": self.args, "valid": self.valid, "reason": self.reason}


class Engine:
    def __init__(self, world: World):
        self.world = world
        self._handlers = {
            "move": self._move,
            "take": self._take,
            "drop": self._drop,
            "use": self._use,
            "talk": self._talk,
            "trade": self._trade,
            "look": self._look,
            "inventory": self._inventory,
        }

    def run(self, state: GameState, actions: list[dict]) -> tuple[GameState, list[ActionResult]]:
        """Run actions in order, stopping at the first failure.

        Returns a new state; the one passed in is never modified.
        """
        state = state.clone()
        results = []
        for action in actions:
            result = self._apply(state, action)
            results.append(result)
            # Stop after a failure, and once the game has ended.
            if not result.valid or state.status != PLAYING:
                break
        return state, results

    def _apply(self, state: GameState, action: dict) -> ActionResult:
        kind, args = "unknown", {}
        try:
            if not isinstance(action, dict):
                raise Rejected("invalid_action")
            kind = str(action.get("type"))
            args = action.get("args") or {}
            if not isinstance(args, dict):
                args = {}
                raise Rejected("invalid_action")
            if state.status != PLAYING:
                raise Rejected("game_over")
            handler = self._handlers.get(kind)
            if handler is None:
                raise Rejected("invalid_action")
            event = handler(state, args)
        except Rejected as rejected:
            event = f"The attempt to {kind} failed: {rejected.code.replace('_', ' ')}."
            return ActionResult(kind, args, False, rejected.code, event)
        ending = self._check_ending(state)
        if ending:
            event = f"{event} {ending}"
        return ActionResult(kind, args, True, None, event)

    # ----- helpers ---------------------------------------------------------

    @staticmethod
    def _text(args: dict, name: str, required: bool = True) -> str | None:
        value = args.get(name)
        if value is None or value == "":
            if required:
                raise Rejected("invalid_action")
            return None
        if not isinstance(value, str):
            raise Rejected("invalid_action")
        return value

    def _item(self, args: dict) -> str:
        item = self._text(args, "item")
        if item not in self.world.items:
            raise Rejected("unknown_item")
        return item

    def _name(self, thing_id: str) -> str:
        return self.world.name_of(thing_id)

    def _is_present(self, state: GameState, target: str) -> bool:
        """Is this item or fixture within reach?"""
        room = self.world.rooms[state.room]
        return (
            target in state.inventory
            or target in state.room_items[state.room]
            or target in room.get("fixtures", [])
        )

    def _require_shopkeeper(self, state: GameState, args: dict) -> None:
        npc = self._text(args, "npc", required=False)
        shop = self.world.shop
        if state.room != shop["room"] or npc not in (None, shop["id"]):
            raise Rejected("no_npc")

    def _check_ending(self, state: GameState) -> str | None:
        if state.status != PLAYING:
            return None
        if state.health <= 0:
            state.status = LOST
            return self.world.data["lose"]["text"]
        win = self.world.data["win"]
        if state.room == win["room"] and state.flags.get(win["requires"]["flag"]):
            state.status = WON
            return win["text"]
        return None

    # ----- actions ---------------------------------------------------------

    def _move(self, state: GameState, args: dict) -> str:
        direction = self._text(args, "direction", required=False)
        destination = self._text(args, "room", required=False)
        exits = self.world.rooms[state.room]["exits"]
        if direction is None:
            if destination is None:
                raise Rejected("invalid_action")
            direction = next((d for d, r in exits.items() if r == destination), None)
        if direction not in exits:
            raise Rejected("no_exit")
        if destination is not None and exits[direction] != destination:
            raise Rejected("no_exit")
        if self._is_locked(state, direction):
            raise Rejected("locked")

        state.room = exits[direction]
        room = self.world.rooms[state.room]
        event = f"You went {direction} to the {room['name']}."
        return event + self._apply_hazard(state, room)

    def _apply_hazard(self, state: GameState, room: dict) -> str:
        hazard = room.get("hazard")
        if not hazard:
            return ""
        safe = hazard.get("safe_if")
        if safe and safe["carrying"] in state.inventory and state.flags.get(safe["flag"]):
            return ""
        before = state.health
        state.health = max(0, state.health - hazard["damage"])
        return f" {hazard['text']} You lost {before - state.health} health."

    def _is_locked(self, state: GameState, direction: str) -> bool:
        locked = self.world.rooms[state.room].get("locked", {})
        return direction in locked and f"{state.room}:{direction}" not in state.unlocked

    def _take(self, state: GameState, args: dict) -> str:
        item = self._item(args)
        if item in state.inventory:
            raise Rejected("already_carried")
        if item not in state.room_items[state.room]:
            raise Rejected("not_here")
        if not self.world.items[item].get("portable"):
            raise Rejected("not_portable")
        if len(state.inventory) >= self.world.inventory_limit:
            raise Rejected("inventory_full")
        state.room_items[state.room].remove(item)
        state.inventory.append(item)
        return f"You took the {self._name(item)}."

    def _drop(self, state: GameState, args: dict) -> str:
        item = self._item(args)
        if item not in state.inventory:
            raise Rejected("not_carried")
        state.inventory.remove(item)
        state.room_items[state.room].append(item)
        return f"You dropped the {self._name(item)}."

    def _use(self, state: GameState, args: dict) -> str:
        item = self._item(args)
        target = self._text(args, "target", required=False)
        if item not in state.inventory:
            raise Rejected("not_carried")
        if any(item in room.get("locked", {}).values() for room in self.world.rooms.values()):
            return self._unlock(state, item, target)
        effect = self.world.items[item].get("use")
        if not effect:
            raise Rejected("cannot_use")
        if "heal" in effect:
            return self._consume_food(state, item, target, effect)
        return self._apply_effect(state, item, target, effect)

    def _unlock(self, state: GameState, key: str, target: str | None) -> str:
        room = self.world.rooms[state.room]
        doors = [d for d, k in room.get("locked", {}).items() if k == key]
        if target is not None:
            matching = [d for d in doors if target in (d, room["exits"][d])]
            if not matching:
                known = (
                    target in room["exits"]
                    or target in room["exits"].values()
                    or self._is_present(state, target)
                )
                raise Rejected("cannot_use" if known else "not_here")
            doors = matching
        if not doors:
            raise Rejected("cannot_use")
        closed = [d for d in doors if self._is_locked(state, d)]
        if not closed:
            raise Rejected("already_unlocked")
        direction = closed[0]
        state.unlocked.append(f"{state.room}:{direction}")
        beyond = self._name(room["exits"][direction])
        return f"You unlocked the way {direction} to the {beyond} with the {self._name(key)}."

    def _consume_food(self, state: GameState, item: str, target: str | None, effect: dict) -> str:
        if target not in (None, item):
            raise Rejected("cannot_use")
        if state.health >= self.world.max_health:
            raise Rejected("health_full")
        before = state.health
        state.health = min(self.world.max_health, state.health + effect["heal"])
        self._consume(state, item, effect)
        return f"You ate the {self._name(item)} and regained {state.health - before} health."

    def _apply_effect(self, state: GameState, item: str, target: str | None, effect: dict) -> str:
        wanted = effect["target"]
        target = target or wanted
        if not self._is_present(state, target):
            raise Rejected("not_here")
        if target != wanted:
            raise Rejected("cannot_use")
        needed = effect.get("requires_flag")
        if needed and not state.flags.get(needed):
            raise Rejected("requirement_not_met")
        state.flags[effect["sets_flag"]] = True
        self._consume(state, item, effect)
        result = effect["sets_flag"].replace("_", " ")
        return (
            f"You used the {self._name(item)} on the {self._name(target)}. "
            f"Now the {result.replace(' ', ' is ', 1)}."
        )

    @staticmethod
    def _consume(state: GameState, item: str, effect: dict) -> None:
        if effect.get("consumed"):
            state.inventory.remove(item)
            state.consumed.append(item)

    def _talk(self, state: GameState, args: dict) -> str:
        self._require_shopkeeper(state, args)
        message = self._text(args, "message", required=False) or ""
        return f'You said to {self.world.shop["name"]}: "{message}"'

    def _trade(self, state: GameState, args: dict) -> str:
        self._require_shopkeeper(state, args)
        mode = self._text(args, "mode")
        if mode not in ("buy", "sell"):
            raise Rejected("invalid_action")
        item = self._item(args)
        return self._buy(state, item) if mode == "buy" else self._sell(state, item)

    def _buy(self, state: GameState, item: str) -> str:
        if item not in state.stock:
            raise Rejected("not_in_stock")
        price = state.stock[item]
        if state.coins < price:
            raise Rejected("not_enough_coins")
        if len(state.inventory) >= self.world.inventory_limit:
            raise Rejected("inventory_full")
        del state.stock[item]
        state.coins -= price
        state.inventory.append(item)
        return f"You bought the {self._name(item)} for {price} coins."

    def _sell(self, state: GameState, item: str) -> str:
        if item not in state.inventory:
            raise Rejected("not_carried")
        if not self.world.items[item].get("sellable"):
            raise Rejected("not_sellable")
        paid = self.world.sell_price(item)
        state.inventory.remove(item)
        state.stock[item] = self.world.items[item]["value"]
        state.coins += paid
        return f"You sold the {self._name(item)} for {paid} coins."

    def _look(self, state: GameState, args: dict) -> str:
        target = self._text(args, "target", required=False)
        if target in (None, state.room):
            return self.describe_room(state)
        shop = self.world.shop
        in_shop = state.room == shop["room"]
        if in_shop and target == shop["id"]:
            return f"{shop['name']} is here: {shop['personality']}."
        if in_shop and target in state.stock:
            return f"The {self._name(target)} is for sale at {state.stock[target]} coins."
        if not self._is_present(state, target):
            raise Rejected("not_here")
        return f"You looked closely at the {self._name(target)}."

    def describe_room(self, state: GameState) -> str:
        room = self.world.rooms[state.room]
        parts = [f"{room['name']}: {room['description'].strip()}"]
        seen = state.room_items[state.room] + room.get("fixtures", [])
        if seen:
            parts.append("You see: " + ", ".join(self._name(i) for i in seen) + ".")
        parts.append("Exits: " + ", ".join(room["exits"]) + ".")
        if state.room == self.world.shop["room"]:
            stock = ", ".join(f"{self._name(i)} ({p} coins)" for i, p in state.stock.items())
            parts.append(f"{self.world.shop['name']} sells: {stock or 'nothing right now'}.")
        return " ".join(parts)

    def _inventory(self, state: GameState, args: dict) -> str:
        if not state.inventory:
            return "You are carrying nothing."
        return "You are carrying: " + ", ".join(self._name(i) for i in state.inventory) + "."
