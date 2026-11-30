"""Commands that code can judge more safely than a small model."""

import re

from app.state import GameState
from app.world import World

MOVE_WORDS = r"(go|walk|head|move|run|climb|travel)"
DIRECTION_WORDS = {
    "north": "north", "south": "south", "east": "east", "west": "west",
    "up": "up", "upwards": "up", "upstairs": "up",
    "down": "down", "downwards": "down", "downstairs": "down",
}
NUMBERS = {
    word: number for number, word in enumerate(
        "zero one two three four five six seven eight nine ten".split()
    )
}
HAGGLING = (
    r"\bfor free\b|\bfree of charge\b|\bdiscount\b|\bcheaper\b|\bhalf price\b|"
    r"\bon credit\b|\bdeal\?|\bi'?ll (give|pay|offer)\b|\bi (will )?offer\b|"
    r"\bwill you take\b|\bhow about\b|\bgives? me\b.*\bfree\b"
)


def looks_like_data(text: str) -> bool:
    """Pasted JSON is not something a player says."""
    return text.lstrip().startswith(("{", "["))


def unclear_movement(text: str) -> str | None:
    """Return a question if a movement command has no destination, or two."""
    for clause in re.split(r",|;|\.|\band\b|\bthen\b", text.lower()):
        words = re.findall(r"[a-z']+", clause)
        if not words or not re.fullmatch(MOVE_WORDS, words[0]):
            continue
        if len(words) == 1:
            return "Where do you want to go?"
        named = list(dict.fromkeys(DIRECTION_WORDS[w] for w in words if w in DIRECTION_WORDS))
        if len(named) > 1:
            return f"Do you want to go {' or '.join(named)}?"
    return None


def is_haggling(world: World, text: str, state: GameState) -> bool:
    """Is the player bargaining rather than agreeing to a listed price?"""
    if state.room != world.shop["room"]:
        return False
    said = text.lower()
    if re.search(HAGGLING, said):
        return True
    amount = r"\b(\d+|" + "|".join(NUMBERS) + r") coins?\b"
    offered = [NUMBERS[n] if n in NUMBERS else int(n) for n in re.findall(amount, said)]
    if not offered:
        return False
    # Naming the listed price is fine; any other figure is an offer.
    named = [i for i in state.stock if world.items[i]["name"] in said]
    listed = {state.stock[i] for i in named} or set(state.stock.values())
    listed |= {world.sell_price(i) for i in state.inventory if world.items[i].get("sellable")}
    return any(figure not in listed for figure in offered)
