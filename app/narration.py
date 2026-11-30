"""Narration written by code. Always true to the state.

Used in mock mode, for refusals, and whenever the model's story fails a check.
"""

from app.engine import ActionResult, Engine
from app.state import PLAYING, GameState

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

NOT_UNDERSTOOD = "The mill creaks. You are not sure how to do that."


def refusal(result: ActionResult) -> str:
    return REFUSALS.get(result.reason, "That doesn't work.")


def facts(engine: Engine, results: list[ActionResult], state: GameState) -> list[str]:
    """What actually happened, in order. Only successful actions are included."""
    done = [r for r in results if r.valid]
    return [r.event for r in done] + surroundings(engine, done, state)


def surroundings(engine: Engine, results: list[ActionResult], state: GameState) -> list[str]:
    """The room you ended up in, described once, if you moved."""
    moved = any(r.valid and r.type == "move" for r in results)
    return [engine.describe_room(state)] if moved and state.status == PLAYING else []


def shop_reply(engine: Engine, state: GameState) -> str:
    world = engine.world
    wares = ", ".join(f"the {world.name_of(i)} for {p}" for i, p in state.stock.items())
    offer = f"Today I have {wares}." if wares else "My shelves are bare today."
    return f'{world.shop["name"]} beams. "Lovely to see you! {offer} No discounts, dear."'


def haggle_reply(engine: Engine, state: GameState) -> str:
    world = engine.world
    wares = ", ".join(f"the {world.name_of(i)} for {p}" for i, p in state.stock.items())
    prices = f" It's {wares}." if wares else ""
    return f'{world.shop["name"]} shakes her head kindly. "My prices are fixed, dear.{prices}"'


def template(engine: Engine, results: list[ActionResult], state: GameState) -> str:
    lines = []
    for result in results:
        if not result.valid:
            continue
        lines.append(shop_reply(engine, state) if result.type == "talk" else result.event)
    lines += surroundings(engine, results, state)
    lines += [refusal(r) for r in results if not r.valid]
    return " ".join(lines) or NOT_UNDERSTOOD
