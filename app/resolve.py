"""Match a player's words to ids from world.yaml. Used by both parsers."""

import re

from app.world import World

DIRECTIONS = {
    "north": "north", "n": "north", "south": "south", "s": "south",
    "east": "east", "e": "east", "west": "west", "w": "west",
    "up": "up", "u": "up", "upstairs": "up",
    "down": "down", "d": "down", "downstairs": "down",
}

ARTICLES = r"\b(the|a|an|some|my|this|that)\b"


class Ambiguous(Exception):
    """The words fit more than one thing within reach."""

    def __init__(self, phrase: str, options: list[str]):
        super().__init__(phrase)
        self.phrase = phrase
        self.options = options


def clean(phrase: str) -> str:
    return " ".join(re.sub(ARTICLES, " ", phrase.lower()).split())


def resolve_thing(world: World, phrase: str, scope: list[str]) -> str:
    """Find an item or fixture id, preferring things in `scope`."""
    phrase = clean(phrase)
    things = {**world.items, **world.fixtures}
    for matches in (
        [i for i, t in things.items() if phrase in (t["name"], i)],
        [i for i, t in things.items() if phrase in t.get("aliases", [])],
    ):
        reachable = [i for i in matches if i in scope]
        if len(reachable) > 1:
            raise Ambiguous(phrase, reachable)
        if matches:
            return (reachable or matches)[0]
    return phrase.replace(" ", "_")  # unknown: the engine will reject it


def resolve_room(world: World, phrase: str) -> str | None:
    """Find a room id from its id, full name or one word of its name."""
    phrase = clean(phrase)
    for room_id, room in world.rooms.items():
        name = room["name"].lower()
        if phrase in (room_id, room_id.replace("_", " "), name):
            return room_id
    matches = [rid for rid, room in world.rooms.items() if phrase in room["name"].lower().split()]
    return matches[0] if len(matches) == 1 else None
