"""Rule-based corrections for mistakes small models make often.

They only change which actions are attempted. The engine still checks every one.
"""

import re

from app.mock_ai import MockAI
from app.resolve import DIRECTIONS
from app.state import GameState
from app.world import World

FALLBACK_TYPES = {"move", "take", "drop", "use", "trade"}


def repair(world: World, actions: list[dict], text: str) -> list[dict]:
    """Fix actions that cannot be what the player meant."""
    return [_repair_one(world, action, text.lower().strip()) for action in actions]


def _repair_one(world: World, action: dict, said: str) -> dict:
    kind, args = action["type"], action["args"]
    item, target = args.get("item"), args.get("target")

    # "eat the apple" read as "take the apple"
    if kind == "take" and re.match(r"(eat|consume|munch)\b", said):
        if "heal" in world.items.get(item, {}).get("use", {}):
            return {"type": "use", "args": {"item": item}}
    if kind != "use":
        return action
    # "climb the ladder" read as using a ladder
    if item not in world.items and target in DIRECTIONS and re.match(r"(climb|go)\b", said):
        return {"type": "move", "args": {"direction": target}}
    # "light the lantern with the oil" read the wrong way round
    wanted = world.items.get(item, {}).get("use", {}).get("target")
    reverse = world.items.get(target, {}).get("use", {}).get("target")
    if item in world.items and wanted != target and reverse == item:
        return {"type": "use", "args": {"item": target, "target": item}}
    return action


def fallback(world: World, text: str, state: GameState) -> list[dict]:
    """When the model returns nothing, accept a plain command that rules can read.

    Small models sometimes decide an action is impossible and drop it. The engine,
    not the model, should refuse it.
    """
    said = text.lower()
    if re.search(r"\b(not|never|don'?t|do not)\b", said):
        return []
    parsed = MockAI(world).parse(text, state)
    for action in parsed.actions:
        item = action["args"].get("item")
        if action["type"] not in FALLBACK_TYPES or (item and item not in world.items):
            return []
    return parsed.actions
