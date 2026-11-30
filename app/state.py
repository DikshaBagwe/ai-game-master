"""The mutable game state and its rule checks."""

import copy
from dataclasses import asdict, dataclass, field

from app.world import World

PLAYING, WON, LOST = "playing", "won", "lost"


@dataclass
class GameState:
    room: str
    inventory: list[str]
    health: int
    coins: int
    room_items: dict[str, list[str]]
    stock: dict[str, int]  # item id -> price
    flags: dict[str, bool] = field(default_factory=dict)
    status: str = PLAYING
    consumed: list[str] = field(default_factory=list)
    unlocked: list[str] = field(default_factory=list)  # "room_id:direction"

    def clone(self) -> "GameState":
        return copy.deepcopy(self)

    def public(self) -> dict:
        """The state shape returned by the API."""
        return {
            "room": self.room,
            "inventory": list(self.inventory),
            "health": self.health,
            "coins": self.coins,
            "flags": dict(self.flags),
            "status": self.status,
        }

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        return cls(**copy.deepcopy(data))


def new_state(world: World) -> GameState:
    start = world.data["start"]
    return GameState(
        room=start["room"],
        inventory=list(start["inventory"]),
        health=start["health"],
        coins=start["coins"],
        room_items={rid: list(room.get("items", [])) for rid, room in world.rooms.items()},
        stock=dict(world.shop["stock"]),
    )


def find_violations(world: World, state: GameState) -> list[str]:
    """Check the invariants that must hold after every turn. Empty means healthy."""
    problems = []
    if state.room not in world.rooms:
        problems.append("unknown room")
    if len(state.inventory) > world.inventory_limit:
        problems.append("inventory over limit")
    if not 0 <= state.health <= world.max_health:
        problems.append("health out of range")
    if state.coins < 0:
        problems.append("negative coins")
    if (state.health == 0) != (state.status == LOST):
        problems.append("health and status disagree")

    everywhere = list(state.inventory) + list(state.stock) + list(state.consumed)
    for items in state.room_items.values():
        everywhere += items
    if sorted(everywhere) != sorted(world.items):
        problems.append("item conservation broken")
    if any(not world.items.get(i, {}).get("portable") for i in state.inventory):
        problems.append("non-portable item carried")
    return problems
